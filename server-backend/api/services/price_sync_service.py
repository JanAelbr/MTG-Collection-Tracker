import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from lib.config import normalize_set_code
from lib.run_log import get_logger
from util.card_finishes import card_price_key, finish_label
from util.card_popularity import (
    SALE_PRICE_EPSILON,
    last_sale_day_metric_pairs,
    load_popularity_map,
    popularity_from_snapshots,
)
from util.last_price_sync import (
    empty_price_sync_movers,
    load_last_price_sync,
    movers_have_rows,
    normalize_price_sync_movers,
    save_last_price_sync,
)
from util.price_history import load_last_updated_display, prices_are_outdated
from util.set_families import expand_set_codes_with_families

log = get_logger(__name__)

_lock = threading.Lock()
_state = {
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "message": None,
    "error": None,
    "prices_unchanged": False,
    "progress": None,
    "processed": 0,
    "total": 0,
    "movers": empty_price_sync_movers(),
    "cards": [],
}


class PriceSyncError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _update_sync_progress(
    *,
    percent: float,
    message: str,
    processed: int | None = None,
    total: int | None = None,
    log_line: bool = False,
) -> None:
    clamped = max(0, min(100, int(round(percent))))
    with _lock:
        _state["progress"] = clamped
        _state["message"] = message
        if processed is not None:
            _state["processed"] = int(processed)
        if total is not None:
            _state["total"] = int(total)
        current_processed = _state["processed"]
        current_total = _state["total"]
    if log_line:
        counts = ""
        if current_total:
            counts = f" {current_processed}/{current_total}"
        log.info("Price sync %s%%%s: %s", clamped, counts, message)


def resolve_price_sync_scope(
    conn: sqlite3.Connection,
    *,
    set_code: str | None = None,
) -> tuple[set[str], set[str]]:
    """Return (sets to scan, sets to price in full including unowned prints).

    Prices live in the shared catalog, so the scope is the union of every
    profile's favourites and owned prints.
    """
    from util.profile_demand import collect_catalog_demand

    if set_code:
        full_sets = expand_set_codes_with_families(
            conn,
            [code for code in [normalize_set_code(set_code)] if code],
        )
        return full_sets, full_sets

    if _scope_uses_connection(conn):
        from util.profile_demand import load_profile_demand

        demand = load_profile_demand(conn)
    else:
        demand = collect_catalog_demand()
    favourite_sets = expand_set_codes_with_families(conn, sorted(demand.favourite_sets))
    return favourite_sets | demand.owned_set_codes, favourite_sets


def resolve_price_sync_set_codes(
    conn: sqlite3.Connection,
    *,
    set_code: str | None = None,
) -> set[str]:
    scan_codes, _full_sets = resolve_price_sync_scope(conn, set_code=set_code)
    return scan_codes


def _scope_uses_connection(conn: sqlite3.Connection) -> bool:
    """True when ``conn`` is the whole collection (single file or a unit-test database)."""
    from lib.db import get_layout, main_database_path, single_database_path

    if single_database_path() is not None:
        return True
    main = main_database_path(conn)
    if not main:
        return True
    try:
        return not Path(main).resolve().is_relative_to(get_layout().profiles_dir.resolve())
    except OSError:
        return True


def _record_profile_snapshots(*, force: bool) -> None:
    """Daily value snapshot for every profile, each on its own connection."""
    from api.services.storage_service import record_daily_collection_snapshot
    from lib.db import connect_catalog, single_database_path
    from util.profile_demand import iter_profile_connections, list_profile_ids

    if single_database_path() is not None or not list_profile_ids():
        snap_conn = connect_catalog(row_factory=sqlite3.Row)
        try:
            saved = record_daily_collection_snapshot(snap_conn, skip_if_unchanged=not force)
            snap_conn.commit()
        except Exception:
            log.exception("Daily collection snapshot failed")
            return
        finally:
            snap_conn.close()
        if saved.get("unchanged"):
            log.info("Daily collection snapshot unchanged")
        else:
            log.info("Daily collection snapshot saved")
        return

    for profile_id, snap_conn in iter_profile_connections(row_factory=sqlite3.Row):
        try:
            saved = record_daily_collection_snapshot(snap_conn, skip_if_unchanged=not force)
            snap_conn.commit()
        except Exception:
            log.exception("Daily collection snapshot failed for profile %s", profile_id)
            continue
        if saved.get("unchanged"):
            log.info("Daily collection snapshot unchanged for profile %s", profile_id)
        else:
            log.info("Daily collection snapshot saved for profile %s", profile_id)


def _profile_owned_keys(conn: sqlite3.Connection) -> set[tuple[str, str, int]]:
    from util.profile_demand import load_profile_demand

    demand = load_profile_demand(conn)
    return demand.purchase_keys | demand.deck_owned_keys


def _move_key(move: dict) -> tuple[str, str, int] | None:
    """Print key, or None when the move does not name a print (kept for every profile)."""
    set_code = normalize_set_code(move.get("setCode")) or ""
    number = str(move.get("collectorNumber") or "").strip()
    if not set_code or not number:
        return None
    try:
        finish_id = int(move.get("finishId"))
    except (TypeError, ValueError):
        raw_id = str(move.get("id") or "")
        parts = raw_id.split("|")
        try:
            finish_id = int(parts[2]) if len(parts) >= 3 else 0
        except ValueError:
            finish_id = 0
    return set_code, number, finish_id


def _profile_owns_move(move: dict, owned: set[tuple[str, str, int]]) -> bool:
    key = _move_key(move)
    return key is None or key in owned


def scope_price_moves_to_profile(
    conn: sqlite3.Connection,
    movers,
    cards,
) -> tuple[dict, list]:
    """Price sync records moves for prints owned by any profile; keep this profile's."""
    from util.cardmarket_prices import _rank_price_movers

    owned = _profile_owned_keys(conn)
    card_list = [card for card in cards or [] if isinstance(card, dict)]
    scoped_cards = [card for card in card_list if _profile_owns_move(card, owned)]
    if scoped_cards and all("percent" in card and "delta" in card for card in scoped_cards):
        return _rank_price_movers(scoped_cards), scoped_cards
    normalized = normalize_price_sync_movers(movers)
    return {
        view: {
            side: [move for move in normalized[view][side] if _profile_owns_move(move, owned)]
            for side in ("risers", "fallers")
        }
        for view in ("absolute", "relative")
    }, scoped_cards


def _mark_price_sync_checked() -> None:
    from util.price_history import mark_price_sync_checked

    try:
        mark_price_sync_checked()
    except Exception:
        log.exception("Could not mark price sync as checked")


def _run_price_sync(
    set_codes: set[str],
    extra_qualifying_sets: set[str],
    force: bool,
    download_guide: bool = False,
    explicit_cards: set[tuple[str, str]] | None = None,
    persist_summary: bool = True,
) -> None:
    log.info(
        "Price sync running for %s set(s)%s",
        len(set_codes),
        " (forced)" if force else "",
    )
    last_log_bucket = -1

    def on_progress(percent: float, message: str, processed: int | None = None, total: int | None = None) -> None:
        nonlocal last_log_bucket
        clamped = max(0, min(100, int(round(percent))))
        bucket = clamped // 10
        should_log = bucket != last_log_bucket or clamped >= 100
        if should_log:
            last_log_bucket = bucket
        _update_sync_progress(
            percent=percent,
            message=message,
            processed=processed,
            total=total,
            log_line=should_log,
        )

    try:
        from util.price_sync import update_cardmarket_prices_only

        on_progress(1, "Starting price sync")
        result = update_cardmarket_prices_only(
            set_codes=set_codes,
            extra_qualifying_sets=extra_qualifying_sets,
            explicit_cards=explicit_cards,
            force_cardmarket=download_guide,
            on_progress=on_progress,
        ) or {}
        from api.cache import bump_catalog_epoch
        from api.services.pricing_service import refresh_guide_cache

        applied = bool(result.get("applied") or (result.get("updated_fields") or 0) > 0)
        movers = normalize_price_sync_movers(result.get("movers"))
        message = "Prices unchanged since last sync." if not applied else "Price sync completed"
        if force and not applied:
            message = "Price sync completed. Guide values matched the current prices."
        if applied or force or download_guide:
            on_progress(92, "Refreshing price cache")
            refresh_guide_cache()
            bump_catalog_epoch()
            if persist_summary and (applied or force):
                on_progress(95, "Saving collection snapshots")
                _record_profile_snapshots(force=force)
                _mark_price_sync_checked()
            elif persist_summary:
                message = "Prices unchanged since last sync."
                _mark_price_sync_checked()
                log.info("Price sync found no changes")
        elif persist_summary:
            message = "Prices unchanged since last sync."
            _mark_price_sync_checked()
            log.info("Price sync found no changes")
        else:
            message = "Prices unchanged since last sync."
            log.info("Price sync found no changes")
        cards: list = []
        if persist_summary:
            try:
                previous = load_last_price_sync() or {}
                new_cards = list(result.get("cards") or [])
                if applied:
                    cards = new_cards
                    if not movers_have_rows(movers):
                        movers = empty_price_sync_movers()
                else:
                    cards = new_cards or list(previous.get("cards") or [])
                    if not movers_have_rows(movers):
                        movers = normalize_price_sync_movers(previous.get("movers"))
                stored = save_last_price_sync({
                    "syncedAt": _utc_now(),
                    "applied": applied,
                    "pricesUnchanged": not applied,
                    "message": message,
                    "movers": movers,
                    "cards": cards,
                })
                movers = stored["movers"]
                cards = stored.get("cards") or []
            except Exception:
                log.exception("Could not store last price sync")
                cards = result.get("cards") or []
        else:
            movers = empty_price_sync_movers()
        with _lock:
            _state["status"] = "completed"
            _state["finished_at"] = _utc_now()
            _state["message"] = message
            _state["error"] = None
            _state["prices_unchanged"] = not applied
            _state["progress"] = 100
            _state["processed"] = _state.get("processed") or 0
            _state["total"] = _state.get("total") or 0
            _state["movers"] = movers
            _state["cards"] = cards
        log.info("Price sync completed")
    except Exception as exc:
        log.exception("Price sync failed")
        with _lock:
            _state["status"] = "failed"
            _state["finished_at"] = _utc_now()
            _state["message"] = "Price sync failed"
            _state["error"] = str(exc)
            _state["prices_unchanged"] = False
            _state["progress"] = None
            _state["processed"] = 0
            _state["total"] = 0
            _state["movers"] = empty_price_sync_movers()
            _state["cards"] = []


def start_price_sync(
    conn: sqlite3.Connection,
    *,
    set_code: str | None = None,
    collector_number: str | None = None,
    force: bool = False,
) -> dict:
    number = str(collector_number or "").strip()
    explicit_cards: set[tuple[str, str]] = set()
    if number:
        code = normalize_set_code(set_code)
        if not code:
            raise PriceSyncError("A set code is required to sync one card")
        set_codes = {code}
        extra_qualifying_sets: set[str] = set()
        explicit_cards = {(code, number)}
        download_guide = force
        persist_summary = False
    else:
        set_codes, extra_qualifying_sets = resolve_price_sync_scope(conn, set_code=set_code)
        download_guide = force or not set_code
        persist_summary = True
    with _lock:
        if _state["status"] == "running":
            raise PriceSyncError("Price sync is already running", status_code=409)
        _state["status"] = "running"
        _state["started_at"] = _utc_now()
        _state["finished_at"] = None
        _state["message"] = "Price sync started"
        _state["error"] = None
        _state["prices_unchanged"] = False
        _state["progress"] = 0
        _state["processed"] = 0
        _state["total"] = 0
        _state["movers"] = empty_price_sync_movers()
        _state["cards"] = []

    if number:
        log.info(
            "Price sync started for %s #%s%s",
            code,
            number,
            " (forced)" if force else "",
        )
    elif set_code:
        log.info(
            "Price sync started for every card in set %s%s",
            normalize_set_code(set_code) or set_code,
            " (forced)" if force else "",
        )
    else:
        log.info(
            "Price sync started for favourite sets and owned cards (%s set(s)); downloading Cardmarket guide",
            len(set_codes),
        )
    thread = threading.Thread(
        target=_run_price_sync,
        args=(set_codes, extra_qualifying_sets, force, download_guide, explicit_cards, persist_summary),
        daemon=True,
    )
    thread.start()
    return {"started": True}


def list_art_style_card_movers(
    conn: sqlite3.Connection,
    *,
    set_code: str | None,
    art_style: str | None,
    limit: int = 200,
) -> list[dict]:
    from util.card_finishes import (
        FINISH_ETCHED,
        FINISH_FOIL,
        FINISH_NONFOIL,
        finish_label,
    )
    from util.price_history import get_price_snapshot_dates

    normalized = normalize_set_code(set_code) or str(set_code or "").strip().upper()
    style = str(art_style or "").strip()
    if not normalized or not style:
        raise PriceSyncError("setCode and artStyle are required", status_code=400)

    dates = get_price_snapshot_dates(conn)
    previous_date = dates[1] if len(dates) > 1 else None
    previous_prices: dict[tuple[str, int], float] = {}
    if previous_date:
        for row in conn.execute(
            """
            SELECT collector_number, finish, price
            FROM card_prices
            WHERE set_code = ? AND price_date = ?
            """,
            (normalized, previous_date),
        ):
            number = str(row[0] if not isinstance(row, sqlite3.Row) else row["collector_number"])
            finish = int(row[1] if not isinstance(row, sqlite3.Row) else row["finish"])
            price = float(row[2] if not isinstance(row, sqlite3.Row) else row["price"])
            previous_prices[(number, finish)] = price

    catalog = conn.execute(
        """
        SELECT name, collector_number, art_style,
               market_value, market_value_foil, market_value_etched,
               COALESCE(has_nonfoil, 1) AS has_nonfoil,
               COALESCE(has_foil, 1) AS has_foil,
               COALESCE(has_etched, 0) AS has_etched
        FROM cards
        WHERE set_code = ? AND COALESCE(art_style, '') = ?
        """,
        (normalized, style),
    ).fetchall()

    def field(row, key, index):
        if isinstance(row, sqlite3.Row) and key in row.keys():
            return row[key]
        return row[index]

    moves: list[dict] = []
    finishes = (
        (FINISH_NONFOIL, "market_value", "has_nonfoil", 3, 6),
        (FINISH_FOIL, "market_value_foil", "has_foil", 4, 7),
        (FINISH_ETCHED, "market_value_etched", "has_etched", 5, 8),
    )
    for card in catalog:
        name = str(field(card, "name", 0) or "").strip()
        number = str(field(card, "collector_number", 1) or "").strip()
        for finish_id, value_key, flag_key, value_index, flag_index in finishes:
            if not int(field(card, flag_key, flag_index) or 0):
                continue
            raw_current = field(card, value_key, value_index)
            try:
                current = float(raw_current) if raw_current is not None else 0.0
            except (TypeError, ValueError):
                current = 0.0
            previous = float(previous_prices.get((number, finish_id), 0.0) or 0.0)
            if previous <= 0 or current == previous:
                continue
            delta = current - previous
            finish = finish_label(finish_id)
            label = name or f"{normalized} #{number}"
            if finish:
                label = f"{label} ({finish})"
            moves.append({
                "id": f"{normalized}|{number}|{finish_id}",
                "label": label,
                "setCode": normalized,
                "collectorNumber": number,
                "artStyle": style,
                "finish": finish,
                "previous": previous,
                "current": current,
                "delta": delta,
                "percent": (delta / previous) * 100,
            })

    moves.sort(key=lambda item: (abs(item["delta"]), abs(item["percent"])), reverse=True)
    return moves[: max(0, limit)]


def _attach_price_sync_popularity(conn: sqlite3.Connection, cards: list[dict]) -> list[dict]:
    if not cards:
        return cards
    try:
        popularity_map = load_popularity_map(conn)
    except sqlite3.Error:
        return cards
    attached = []
    for card in cards:
        next_card = dict(card)
        finish = next_card.get("finishId")
        if finish is None:
            finish = next_card.get("finish")
        key = card_price_key(
            str(next_card.get("setCode") or ""),
            str(next_card.get("collectorNumber") or ""),
            finish,
        )
        if next_card.get("owned") is None:
            next_card["owned"] = True
        next_card["popularity"] = popularity_map.get(key) or popularity_from_snapshots([])
        attached.append(next_card)
    return attached


def _optional_move_price(value) -> float | None:
    try:
        number = float(value) if value is not None else 0.0
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _avg1_move_fields(previous, current) -> dict:
    prev = _optional_move_price(previous)
    curr = _optional_move_price(current)
    moved = (
        prev is not None
        and curr is not None
        and abs(curr - prev) >= SALE_PRICE_EPSILON
    )
    delta = (curr - prev) if moved else 0.0
    return {
        "avg1Previous": prev,
        "avg1Current": curr,
        "avg1Delta": delta,
        "avg1Percent": (delta / prev) * 100 if moved and prev else 0.0,
    }


def _cards_have_avg1_day_fields(cards: list[dict]) -> bool:
    return any(
        "avg1Current" in card or "avg1Previous" in card
        for card in cards
    )


def _catalog_rows_for_prints(
    conn: sqlite3.Connection,
    keys: list[tuple[str, str, int]],
) -> dict[tuple[str, str], sqlite3.Row | tuple]:
    lookup: dict[tuple[str, str], sqlite3.Row | tuple] = {}
    prints = list(dict.fromkeys((set_code, number) for set_code, number, _finish in keys))
    if not prints:
        return lookup
    try:
        for index in range(0, len(prints), 400):
            chunk = prints[index:index + 400]
            placeholders = ",".join("(?, ?)" for _ in chunk)
            params = [value for pair in chunk for value in pair]
            rows = conn.execute(
                f"""
                SELECT set_code, collector_number, name, art_style, image_uri
                FROM cards
                WHERE (set_code, collector_number) IN ({placeholders})
                """,
                params,
            ).fetchall()
            for row in rows:
                lookup[(str(row[0] or "").upper(), str(row[1] or ""))] = row
    except sqlite3.Error:
        return {}
    return lookup


def _attach_avg1_day_moves(conn: sqlite3.Connection, cards: list[dict]) -> list[dict]:
    """Fill Avg 1 day diffs, and add finishes whose Avg 1 day moved without Trend."""
    try:
        pairs = last_sale_day_metric_pairs(conn)
    except sqlite3.Error:
        pairs = {}
    stored_avg1 = _cards_have_avg1_day_fields(cards)
    attached = []
    seen: set[tuple[str, str, int]] = set()
    for card in cards:
        next_card = dict(card)
        key = _move_key(next_card)
        if key:
            seen.add(key)
        if not stored_avg1 and key and key in pairs:
            next_card.update(_avg1_move_fields(
                pairs[key].get("avg1Previous"),
                pairs[key].get("avg1Current"),
            ))
        attached.append(next_card)
    if stored_avg1 or not pairs:
        return attached

    try:
        owned = _profile_owned_keys(conn)
    except sqlite3.Error:
        owned = set()
    missing = []
    for key, pair in pairs.items():
        if key in seen:
            continue
        if key not in owned:
            continue
        fields = _avg1_move_fields(pair.get("avg1Previous"), pair.get("avg1Current"))
        if not fields["avg1Delta"]:
            continue
        missing.append((key, pair, fields))
    if not missing:
        return attached

    lookup = _catalog_rows_for_prints(conn, [item[0] for item in missing])
    for key, pair, fields in missing:
        set_code, number, finish_id = key
        extra = lookup.get((set_code, number))
        name = str((extra[2] if extra else "") or "").strip()
        art_style = str((extra[3] if extra else "") or "").strip()
        image_uri = str((extra[4] if extra else "") or "").strip()
        finish = finish_label(finish_id)
        label = name or f"{set_code} #{number}".strip()
        if finish:
            label = f"{label} ({finish})"
        trend_prev = _optional_move_price(pair.get("trendPrevious")) or 0.0
        trend_curr = _optional_move_price(pair.get("trendCurrent")) or 0.0
        trend_moved = trend_prev > 0 and trend_curr != trend_prev
        trend_delta = (trend_curr - trend_prev) if trend_moved else 0.0
        attached.append({
            "id": f"{set_code}|{number}|{finish_id}",
            "label": label,
            "name": name,
            "setCode": set_code,
            "collectorNumber": number,
            "artStyle": art_style,
            "finish": finish,
            "finishId": finish_id,
            "owned": True,
            "imageUri": image_uri,
            "previous": trend_prev,
            "current": trend_curr,
            "delta": trend_delta,
            "percent": (trend_delta / trend_prev) * 100 if trend_prev > 0 else 0.0,
            **fields,
        })
    return attached


def hydrate_price_sync_cards(conn: sqlite3.Connection, cards) -> list:
    items = [dict(card) for card in cards or [] if isinstance(card, dict)]
    pending = []
    for card in items:
        if card.get("imageUri") and card.get("name"):
            continue
        set_code = str(card.get("setCode") or "").strip().upper()
        number = str(card.get("collectorNumber") or "").strip()
        if set_code and number:
            pending.append((set_code, number))
    hydrated = items
    if pending:
        lookup = {}
        unique = list(dict.fromkeys(pending))
        try:
            for index in range(0, len(unique), 400):
                chunk = unique[index:index + 400]
                placeholders = ",".join("(?, ?)" for _ in chunk)
                params = [value for pair in chunk for value in pair]
                rows = conn.execute(
                    f"""
                    SELECT set_code, collector_number, name, image_uri
                    FROM cards
                    WHERE (set_code, collector_number) IN ({placeholders})
                    """,
                    params,
                ).fetchall()
                for row in rows:
                    lookup[(str(row[0] or "").upper(), str(row[1] or ""))] = row
        except sqlite3.Error:
            lookup = {}
        if lookup:
            hydrated = []
            for card in items:
                key = (
                    str(card.get("setCode") or "").strip().upper(),
                    str(card.get("collectorNumber") or "").strip(),
                )
                extra = lookup.get(key)
                if not extra:
                    hydrated.append(card)
                    continue
                next_card = dict(card)
                if not next_card.get("name") and extra[2]:
                    next_card["name"] = extra[2]
                if not next_card.get("imageUri") and extra[3]:
                    next_card["imageUri"] = extra[3]
                hydrated.append(next_card)
    return _attach_price_sync_popularity(conn, _attach_avg1_day_moves(conn, hydrated))


def get_price_sync_status(conn: sqlite3.Connection) -> dict:
    last_sync = load_last_price_sync()
    if last_sync:
        last_movers, last_cards = scope_price_moves_to_profile(
            conn, last_sync.get("movers"), last_sync.get("cards"),
        )
        last_sync = {
            **last_sync,
            "movers": last_movers,
            "cards": hydrate_price_sync_cards(conn, last_cards),
        }
    with _lock:
        state_movers = _state.get("movers")
        state_cards = list(_state.get("cards") or [])
        snapshot = {
            "status": _state["status"],
            "startedAt": _state["started_at"],
            "finishedAt": _state["finished_at"],
            "message": _state["message"],
            "error": _state["error"],
            "pricesUnchanged": bool(_state.get("prices_unchanged")),
            "progress": _state.get("progress"),
            "processed": int(_state.get("processed") or 0),
            "total": int(_state.get("total") or 0),
        }
    movers, cards = scope_price_moves_to_profile(conn, state_movers, state_cards)
    if snapshot["status"] != "running" and not movers_have_rows(movers) and last_sync:
        movers = last_sync.get("movers") or empty_price_sync_movers()
    if not cards and last_sync:
        cards = last_sync.get("cards") or []
    cards = hydrate_price_sync_cards(conn, cards)
    return {
        **snapshot,
        "movers": movers,
        "cards": cards,
        "lastSync": last_sync,
        "lastPriceUpdate": load_last_updated_display(conn),
        "pricesOutdated": prices_are_outdated(conn),
    }
