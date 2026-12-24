import sqlite3
import time
from datetime import date

from lib.art_styles import get_art_style
from lib.config import (
    HTTP_USER_AGENT,
    canonical_set_code_lower,
    normalize_set_code,
)
from lib.db import connect_catalog
from lib.run_log import BuildTimer, get_logger
from util.cardmarket_prices import sync_prices_from_guide
from util.last_price_sync import empty_price_sync_movers
from util.card_finishes import card_finish_flags, scryfall_is_surge_foil
from util.card_popularity import ensure_card_sale_snapshots_table
from util.card_prices import ensure_card_prices_table, load_existing_card_prices
from util.cardmarket_urls import load_existing_cardmarket_urls, merge_cardmarket_urls
from util.scryfall_card import (
    card_cmc,
    card_color_identity_json,
    card_colors_json,
    card_image_uri,
    card_image_uri_back,
    card_is_basic_land,
    card_legalities_json,
    card_mana_cost,
    card_oracle_text,
    card_power,
    card_primary_type,
    card_rarity,
    card_scryfall_id,
    card_toughness,
    card_type_line,
    cardmarket_url as scryfall_cardmarket_url,
)
from util.alchemy_cards import is_alchemy_collector_number, is_alchemy_scryfall_card
from util.card_name_roles import refresh_card_name_roles_for_card
from util.scryfall_client import scryfall_get
from util.set_catalog import upsert_set_from_card
from util.tracked_sets import list_tracked_set_codes

HEADERS = {"User-Agent": HTTP_USER_AGENT}
INSERT_CARD_SQL = """
INSERT OR REPLACE INTO cards (
    id, set_code, collector_number, name, art_style,
    market_value, market_value_foil, market_value_etched, has_nonfoil, has_foil, has_etched,
    is_surge_foil,
    image_uri, image_uri_back, cardmarket_url, cardmarket_url_foil, scryfall_cardmarket_url,
    colors, type_line, card_type,
    color_identity, oracle_text, mana_cost, cmc, legalities, is_basic_land, scryfall_id,
    power, toughness, rarity
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

log = get_logger(__name__)

MISSING_POWER_METADATA_SQL = """
SELECT COUNT(*) FROM cards
WHERE set_code = ?
  AND COALESCE(is_basic_land, 0) = 0
  AND COALESCE(card_type, '') != 'land'
  AND (
    (mana_cost IS NULL OR TRIM(mana_cost) = '')
    AND (cmc IS NULL OR cmc = 0)
  )
  AND (rarity IS NULL OR TRIM(rarity) = '')
"""


def count_cards_missing_power_metadata(cursor, set_code: str) -> int:
    return cursor.execute(
        MISSING_POWER_METADATA_SQL,
        (set_code.upper(),),
    ).fetchone()[0]


def set_catalog_is_complete(cursor, set_code: str) -> bool:
    set_code = set_code.upper()
    card_count = cursor.execute(
        "SELECT COUNT(*) FROM cards WHERE set_code = ?",
        (set_code,),
    ).fetchone()[0]
    if card_count == 0:
        return False
    if count_cards_missing_power_metadata(cursor, set_code) > 0:
        return False
    row = cursor.execute(
        "SELECT catalog_synced_at FROM sets WHERE set_code = ?",
        (set_code,),
    ).fetchone()
    return bool(row and row[0])


def mark_catalog_synced(cursor, set_code: str, synced_at: str) -> None:
    set_code = set_code.upper()
    cursor.execute(
        """
        INSERT INTO sets (set_code, name, released_at, scryfall_uri, icon_svg_uri, updated_at, catalog_synced_at)
        VALUES (?, ?, NULL, NULL, NULL, ?, ?)
        ON CONFLICT(set_code) DO UPDATE SET
            catalog_synced_at = excluded.catalog_synced_at,
            updated_at = excluded.updated_at
        """,
        (set_code, set_code, synced_at, synced_at),
    )


def get_set_codes() -> list[str]:
    """Tracked sets plus deck print sets across every profile (lowercase codes)."""
    from util.profile_demand import collect_catalog_demand

    with connect_catalog(row_factory=None) as conn:
        tracked_sets = {
            canonical_set_code_lower(code)
            for code in list_tracked_set_codes(conn)
        }
    deck_sets = {
        canonical_set_code_lower(code)
        for code in collect_catalog_demand().deck_set_codes
    }
    return sorted(code for code in (tracked_sets | deck_sets) if code)


def scryfall_search_url(set_code: str) -> str:
    return (
        f"https://api.scryfall.com/cards/search"
        f"?q=set:{set_code}&unique=prints&order=set"
    )


def iter_scryfall_set_cards(set_code: str, *, force: bool = False) -> list[dict]:
    cards: list[dict] = []
    url = scryfall_search_url(str(set_code).lower())
    while url:
        payload = fetch_scryfall_page(url, force=force)
        if not payload:
            break
        cards.extend(payload.get("data") or [])
        url = payload.get("next_page") if payload.get("has_more") else None
    return cards


def fetch_scryfall_page(url: str, *, force: bool = False) -> dict | None:
    response = scryfall_get(
        url,
        headers=HEADERS,
        timeout=30,
        logger=log,
        label="Scryfall catalog page",
        force=force,
    )
    if response.status_code != 200:
        log.error("Scryfall request failed: HTTP %s", response.status_code)
        log.error("%s", response.text)
        return None
    return response.json()


def _deck_collector_numbers(conn: sqlite3.Connection, set_code: str) -> set[str]:
    """Prints already sitting in a deck for this set, before the catalog row exists."""
    from lib.db import table_schema

    if table_schema(conn, "deck_cards") != "main":
        return set()
    rows = conn.execute(
        """
        SELECT collector_number
        FROM deck_cards
        WHERE UPPER(set_code) = ?
          AND collector_number IS NOT NULL
        """,
        (set_code.upper(),),
    ).fetchall()
    return {str(number) for (number,) in rows if number is not None and str(number) != ""}


def _keep_deck_print(card: dict, deck_numbers: set[str]) -> bool:
    """Keep a non-paper printing when a deck already names that exact print.

    Arena Alchemy and rebalanced cards stay excluded. MTGO-only prints such as
    Vintage Masters are stored when the deck was built before the set was loaded.
    """
    number = str(card.get("collector_number") or "")
    if number not in deck_numbers or is_alchemy_collector_number(number):
        return False
    promo_types = {str(value).lower() for value in (card.get("promo_types") or [])}
    if promo_types & {"alchemy", "rebalanced"}:
        return False
    return True


def upsert_card(
    cursor,
    set_code: str,
    card: dict,
    price_date: str,
    owned_set_codes: set[str] | None = None,
    *,
    guide: dict | None = None,
    deck_numbers: set[str] | None = None,
) -> None:
    if is_alchemy_scryfall_card(card) and not _keep_deck_print(card, deck_numbers or set()):
        return
    collector_number = str(card.get("collector_number", ""))
    market_value, market_value_foil, market_value_etched = load_existing_card_prices(
        cursor, set_code, collector_number,
    )
    existing_nonfoil_url, existing_foil_url = load_existing_cardmarket_urls(
        cursor, set_code, collector_number,
    )
    has_nonfoil, has_foil, has_etched = card_finish_flags(card)
    if "promo_types" in card:
        is_surge_foil = 1 if scryfall_is_surge_foil(card) else 0
    else:
        # Partial Scryfall payloads omit promo_types; keep any prior surge flag.
        existing_surge = cursor.execute(
            """
            SELECT is_surge_foil
            FROM cards
            WHERE set_code = ? AND collector_number = ?
            """,
            (set_code.upper(), collector_number),
        ).fetchone()
        if existing_surge is not None and existing_surge[0] not in (None, ""):
            try:
                is_surge_foil = 1 if int(existing_surge[0]) else 0
            except (TypeError, ValueError):
                is_surge_foil = 1 if existing_surge[0] else 0
        else:
            is_surge_foil = 0
    art_style = get_art_style(cursor.connection, set_code, collector_number)
    name = card.get("name", "")
    image_uri = card_image_uri(card)
    image_uri_back = card_image_uri_back(card)
    nonfoil_url, foil_url = merge_cardmarket_urls(
        existing_nonfoil_url,
        existing_foil_url,
        card,
        guide=guide,
    )
    colors = card_colors_json(card)
    type_line = card_type_line(card)
    card_type = card_primary_type(card)
    color_identity = card_color_identity_json(card)
    oracle_text = card_oracle_text(card)
    mana_cost = card_mana_cost(card)
    cmc = card_cmc(card)
    legalities = card_legalities_json(card)
    is_basic_land = card_is_basic_land(card)
    scryfall_id = card_scryfall_id(card)
    power = card_power(card)
    toughness = card_toughness(card)
    rarity = card_rarity(card)
    cursor.execute(
        INSERT_CARD_SQL,
        (
            f"{set_code.upper()}-{collector_number}",
            set_code.upper(),
            collector_number,
            name,
            art_style,
            market_value,
            market_value_foil,
            market_value_etched,
            has_nonfoil,
            has_foil,
            has_etched,
            is_surge_foil,
            image_uri,
            image_uri_back,
            nonfoil_url,
            foil_url,
            scryfall_cardmarket_url(card),
            colors,
            type_line,
            card_type,
            color_identity,
            oracle_text,
            mana_cost,
            cmc,
            legalities,
            is_basic_land,
            scryfall_id,
            power,
            toughness,
            rarity,
        ),
    )
    refresh_card_name_roles_for_card(
        cursor.connection,
        {
            "name": name,
            "type_line": type_line,
            "oracle_text": oracle_text,
            "card_type": card_type,
        },
    )
    if owned_set_codes is None or set_code.upper() in owned_set_codes:
        upsert_set_from_card(cursor, card, price_date)


def log_page_fetch(set_code: str, page_cards: list[dict]) -> None:
    if not page_cards:
        return
    start = page_cards[0].get("collector_number", "")
    end = page_cards[-1].get("collector_number", "")
    log.debug(
        "Fetched %s cards for set %s from %s to %s",
        len(page_cards),
        set_code,
        start,
        end,
    )


def write_price_page(
    cursor,
    set_code: str,
    page_cards: list[dict],
    price_date: str,
    owned_set_codes: set[str] | None = None,
    *,
    guide: dict | None = None,
    deck_numbers: set[str] | None = None,
) -> int:
    kept_numbers = deck_numbers or set()
    written = 0
    for card in page_cards:
        if is_alchemy_scryfall_card(card) and not _keep_deck_print(card, kept_numbers):
            continue
        upsert_card(
            cursor,
            set_code,
            card,
            price_date,
            owned_set_codes,
            guide=guide,
            deck_numbers=kept_numbers,
        )
        written += 1
    log_page_fetch(set_code, page_cards)
    return written


def sync_set_catalog(
    cursor,
    set_code: str,
    today: str,
    owned_set_codes: set[str] | None = None,
    *,
    force_scryfall: bool = False,
) -> int:
    set_code = set_code.lower()
    if not force_scryfall and set_catalog_is_complete(cursor, set_code):
        count = cursor.execute(
            "SELECT COUNT(*) FROM cards WHERE set_code = ?",
            (set_code.upper(),),
        ).fetchone()[0]
        log.debug(
            "Skipping Scryfall catalog sync for %s; local catalog is complete (%s cards)",
            set_code.upper(),
            count,
        )
        return count

    url = scryfall_search_url(set_code)
    log.info("Fetching Scryfall catalog for set %s", set_code.upper())
    log.debug("Scryfall URL: %s", url)
    from util.cardmarket_prices import load_price_guide_index

    guide = load_price_guide_index()
    deck_numbers = _deck_collector_numbers(cursor.connection, set_code)
    count = 0
    while url:
        data = fetch_scryfall_page(url, force=force_scryfall)
        if data is None:
            break
        count += write_price_page(
            cursor,
            set_code,
            data.get("data", []),
            today,
            owned_set_codes,
            guide=guide,
            deck_numbers=deck_numbers,
        )
        # Release the catalog write lock before the next Scryfall request so a
        # price refresh can land while this set is still loading.
        cursor.connection.commit()
        url = data.get("next_page")
        time.sleep(0.1)

    cursor.execute(
        "DELETE FROM cards WHERE set_code = ? AND UPPER(collector_number) LIKE 'A-%'",
        (set_code.upper(),),
    )

    mark_catalog_synced(cursor, set_code, today)
    cursor.connection.commit()
    log.info("Set %s: retrieved %s cards from Scryfall", set_code.upper(), count)
    return count


def update_cardmarket_prices_only(
    *,
    force_cardmarket: bool = False,
    set_codes: set[str] | None = None,
    extra_qualifying_sets: set[str] | None = None,
    explicit_cards: set[tuple[str, str]] | None = None,
    on_progress=None,
) -> dict:
    if not set_codes:
        log.warning("No favourite or owned sets to price; skipping Cardmarket update")
        return {"updated_fields": 0, "applied": False, "movers": empty_price_sync_movers()}

    log.info(
        "Applying Cardmarket prices for set(s): %s%s",
        ", ".join(code.upper() for code in sorted(set_codes)),
        " (forced download)" if force_cardmarket else "",
    )
    timer = BuildTimer(log)
    today = date.today().isoformat()
    conn = connect_catalog(row_factory=None)
    try:
        ensure_card_prices_table(conn)
        ensure_card_sale_snapshots_table(conn)
        conn.commit()
    finally:
        conn.close()

    tracked_set_codes = {normalize_set_code(code) for code in set_codes if normalize_set_code(code)}
    if not tracked_set_codes:
        log.warning("No valid set codes to price; skipping Cardmarket update")
        return {"updated_fields": 0, "applied": False, "movers": empty_price_sync_movers()}
    full_sets = {
        normalize_set_code(code)
        for code in (extra_qualifying_sets or set())
        if normalize_set_code(code)
    }
    with timer.step("Cardmarket price guide"):
        result = sync_prices_from_guide(
            today,
            set_codes=tracked_set_codes,
            extra_qualifying_sets=full_sets or None,
            force_download=force_cardmarket,
            explicit_cards=explicit_cards,
            log=log,
            on_progress=on_progress,
        )

    timer.log_summary("Cardmarket price update timing")
    log.info("Cardmarket price update complete")
    return result
