"""Owned-single popularity inferred from Cardmarket sale-average changes."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone

from lib.db import is_attached_table, table_exists
from util.card_finishes import FINISH_ETCHED, FINISH_FOIL, card_price_key
from util.cardmarket_urls import cardmarket_url_for_finish

MAX_SALE_SNAPSHOT_SYNCS = 50
SALE_PRICE_EPSILON = 0.005
PERFECT_STREAK_DAYS = 7
SNAPSHOT_METRIC_KEYS = ("avg", "avg1", "avg7", "avg30", "trend", "low")
_TIER_RANK = {"none": 0, "quiet": 1, "occasional": 2, "active": 3, "hot": 4, "perfect": 5}


def popularity_tier_rank(tier) -> int:
    return int(_TIER_RANK.get(str(tier or "").strip().lower(), 0))

CARD_SALE_SNAPSHOTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS card_sale_snapshots (
    set_code TEXT NOT NULL,
    collector_number TEXT NOT NULL,
    finish INTEGER NOT NULL CHECK (finish IN (0, 1, 2)),
    avg REAL,
    avg1 REAL,
    avg7 REAL,
    avg30 REAL,
    trend REAL,
    low REAL,
    synced_at TEXT NOT NULL,
    PRIMARY KEY (set_code, collector_number, finish, synced_at)
);

CREATE INDEX IF NOT EXISTS idx_card_sale_snapshots_synced
    ON card_sale_snapshots(synced_at);

CREATE TABLE IF NOT EXISTS card_sale_snapshot_syncs (
    synced_at TEXT PRIMARY KEY
);
"""

_POPULARITY_CACHE: dict[str, dict[str, dict]] = {}


def ensure_card_sale_snapshots_table(conn: sqlite3.Connection) -> None:
    if is_attached_table(conn, "card_sale_snapshots"):
        return
    conn.executescript(CARD_SALE_SNAPSHOTS_TABLE_SQL)
    columns = {
        row[1]
        for row in conn.execute("PRAGMA table_info(card_sale_snapshots)").fetchall()
    }
    if "avg" not in columns:
        conn.execute("ALTER TABLE card_sale_snapshots ADD COLUMN avg REAL")
    _backfill_sale_snapshot_syncs(conn)


def backfill_missing_snapshot_avg(
    conn: sqlite3.Connection,
    guide: dict | None = None,
) -> int:
    """Fill avg on older snapshots that were stored before the column existed."""
    if is_attached_table(conn, "card_sale_snapshots"):
        return 0
    if not table_exists(conn, "card_sale_snapshots"):
        return 0
    missing = conn.execute(
        "SELECT COUNT(*) FROM card_sale_snapshots WHERE avg IS NULL"
    ).fetchone()[0]
    if not missing:
        return 0
    if guide is None:
        from util.cardmarket_prices import load_price_guide_index

        try:
            guide = load_price_guide_index()
        except Exception:
            return 0
    latest = conn.execute(
        "SELECT MAX(synced_at) FROM card_sale_snapshots"
    ).fetchone()[0]
    if not latest:
        return 0
    updated = 0
    if table_exists(conn, "cards"):
        latest_rows = conn.execute(
            f"""
            SELECT
                snapshots.rowid,
                snapshots.finish,
                {_card_column_sql(conn, "cardmarket_url")},
                {_card_column_sql(conn, "cardmarket_url_foil")},
                {_card_column_sql(conn, "has_nonfoil")},
                {_card_column_sql(conn, "has_foil")},
                {_card_column_sql(conn, "has_etched")}
            FROM card_sale_snapshots snapshots
            JOIN cards
              ON cards.set_code = snapshots.set_code
             AND cards.collector_number = snapshots.collector_number
            WHERE snapshots.synced_at = ?
              AND snapshots.avg IS NULL
            """,
            (latest,),
        ).fetchall()
        for row in latest_rows:
            finish = int(_row_get(row, "finish", 1) or 0)
            card = {
                "cardmarket_url": _row_get(row, "cardmarket_url", 2),
                "cardmarket_url_foil": _row_get(row, "cardmarket_url_foil", 3),
                "has_nonfoil": _row_get(row, "has_nonfoil", 4),
                "has_foil": _row_get(row, "has_foil", 5),
                "has_etched": _row_get(row, "has_etched", 6),
            }
            avg = _guide_metrics_for_finish(card, finish, guide).get("avg")
            if avg is None:
                continue
            conn.execute(
                "UPDATE card_sale_snapshots SET avg = ? WHERE rowid = ?",
                (avg, _row_get(row, "rowid", 0)),
            )
            updated += 1
    cursor = conn.execute(
        """
        UPDATE card_sale_snapshots
        SET avg = (
            SELECT latest.avg
            FROM card_sale_snapshots latest
            WHERE latest.set_code = card_sale_snapshots.set_code
              AND latest.collector_number = card_sale_snapshots.collector_number
              AND latest.finish = card_sale_snapshots.finish
              AND latest.synced_at = ?
              AND latest.avg IS NOT NULL
              AND IFNULL(latest.avg1, -1) = IFNULL(card_sale_snapshots.avg1, -1)
              AND IFNULL(latest.avg7, -1) = IFNULL(card_sale_snapshots.avg7, -1)
              AND IFNULL(latest.avg30, -1) = IFNULL(card_sale_snapshots.avg30, -1)
              AND IFNULL(latest.trend, -1) = IFNULL(card_sale_snapshots.trend, -1)
              AND IFNULL(latest.low, -1) = IFNULL(card_sale_snapshots.low, -1)
        )
        WHERE avg IS NULL
          AND synced_at != ?
          AND EXISTS (
            SELECT 1
            FROM card_sale_snapshots latest
            WHERE latest.set_code = card_sale_snapshots.set_code
              AND latest.collector_number = card_sale_snapshots.collector_number
              AND latest.finish = card_sale_snapshots.finish
              AND latest.synced_at = ?
              AND latest.avg IS NOT NULL
              AND IFNULL(latest.avg1, -1) = IFNULL(card_sale_snapshots.avg1, -1)
              AND IFNULL(latest.avg7, -1) = IFNULL(card_sale_snapshots.avg7, -1)
              AND IFNULL(latest.avg30, -1) = IFNULL(card_sale_snapshots.avg30, -1)
              AND IFNULL(latest.trend, -1) = IFNULL(card_sale_snapshots.trend, -1)
              AND IFNULL(latest.low, -1) = IFNULL(card_sale_snapshots.low, -1)
          )
        """,
        (latest, latest, latest),
    )
    updated += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    if updated:
        invalidate_popularity_cache()
    return updated


def invalidate_popularity_cache() -> None:
    _POPULARITY_CACHE.clear()


def _positive_price(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return number


def _prices_changed(previous, current) -> bool:
    left = _positive_price(previous)
    right = _positive_price(current)
    if left is None and right is None:
        return False
    if left is None or right is None:
        return True
    return abs(left - right) >= SALE_PRICE_EPSILON


def sale_averages_changed(previous: dict, current: dict) -> bool:
    return any(
        _prices_changed(previous.get(key), current.get(key))
        for key in ("avg1", "avg7", "avg30")
    )


def snapshot_metrics_unchanged(previous: dict, current: dict) -> bool:
    return not any(
        _prices_changed(previous.get(key), current.get(key))
        for key in SNAPSHOT_METRIC_KEYS
    )


def _backfill_sale_snapshot_syncs(conn: sqlite3.Connection) -> None:
    if is_attached_table(conn, "card_sale_snapshots"):
        return
    if not table_exists(conn, "card_sale_snapshots"):
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS card_sale_snapshot_syncs (
            synced_at TEXT PRIMARY KEY
        )
        """
    )
    existing = conn.execute(
        "SELECT 1 FROM card_sale_snapshot_syncs LIMIT 1"
    ).fetchone()
    if existing:
        return
    conn.execute(
        """
        INSERT OR IGNORE INTO card_sale_snapshot_syncs (synced_at)
        SELECT DISTINCT synced_at FROM card_sale_snapshots
        """
    )


def compact_unchanged_sale_snapshots(conn: sqlite3.Connection) -> int:
    """Drop stored rows that repeat the previous prices for the same finish."""
    if is_attached_table(conn, "card_sale_snapshots"):
        return 0
    if not table_exists(conn, "card_sale_snapshots"):
        return 0
    delete_ids: list[int] = []
    last_key = None
    last_metrics = None
    for row in conn.execute(
        """
        SELECT rowid, set_code, collector_number, finish,
               avg, avg1, avg7, avg30, trend, low, synced_at
        FROM card_sale_snapshots
        ORDER BY set_code, collector_number, finish, synced_at
        """
    ):
        key = (
            str(_row_get(row, "set_code", 1)).upper(),
            str(_row_get(row, "collector_number", 2)),
            int(_row_get(row, "finish", 3) or 0),
        )
        metrics = {
            "avg": _row_get(row, "avg", 4),
            "avg1": _row_get(row, "avg1", 5),
            "avg7": _row_get(row, "avg7", 6),
            "avg30": _row_get(row, "avg30", 7),
            "trend": _row_get(row, "trend", 8),
            "low": _row_get(row, "low", 9),
        }
        if last_key == key and last_metrics is not None and snapshot_metrics_unchanged(last_metrics, metrics):
            delete_ids.append(int(_row_get(row, "rowid", 0)))
            continue
        last_key = key
        last_metrics = metrics
    if not delete_ids:
        return 0
    deleted = 0
    for index in range(0, len(delete_ids), 400):
        chunk = delete_ids[index:index + 400]
        placeholders = ", ".join("?" for _ in chunk)
        cursor = conn.execute(
            f"DELETE FROM card_sale_snapshots WHERE rowid IN ({placeholders})",
            chunk,
        )
        deleted += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    if deleted:
        invalidate_popularity_cache()
    return deleted


def _sale_snapshot_syncs(conn: sqlite3.Connection) -> list[str]:
    if table_exists(conn, "card_sale_snapshot_syncs"):
        rows = conn.execute(
            "SELECT synced_at FROM card_sale_snapshot_syncs ORDER BY synced_at ASC"
        ).fetchall()
        if rows:
            return [str(_row_get(row, "synced_at", 0)) for row in rows]
    if not table_exists(conn, "card_sale_snapshots"):
        return []
    return [
        str(row[0])
        for row in conn.execute(
            "SELECT DISTINCT synced_at FROM card_sale_snapshots ORDER BY synced_at ASC"
        ).fetchall()
    ]


def expand_sale_snapshots(snapshots: list[dict], syncs: list[str]) -> list[dict]:
    """Fill syncs with the last known prices so unchanged rows need not be stored."""
    ordered = sorted(snapshots, key=lambda item: item.get("syncedAt") or "")
    if not syncs:
        return ordered
    expanded: list[dict] = []
    index = 0
    last = None
    for stamp in syncs:
        while index < len(ordered) and (ordered[index].get("syncedAt") or "") <= stamp:
            last = ordered[index]
            index += 1
        if last is None:
            continue
        point = dict(last)
        point["syncedAt"] = stamp
        expanded.append(point)
    return expanded


def sale_inferred(previous: dict, current: dict) -> bool:
    has_sale_avg = any(
        _positive_price(current.get(key)) is not None
        for key in ("avg1", "avg7", "avg30")
    )
    return has_sale_avg and sale_averages_changed(previous, current)


def snapshot_local_day(synced_at) -> date | None:
    text = str(synced_at or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone().date()


def sale_streak_days(sale_days: set, last_day, *, last_sale_inferred: bool) -> int:
    if not last_sale_inferred or last_day is None:
        return 0
    streak = 0
    day = last_day
    while day in sale_days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def popularity_tier(
    sale_count: int,
    compared_syncs: int,
    *,
    last_sale_inferred: bool = False,
    sale_streak_days: int = 0,
) -> str:
    if compared_syncs <= 0:
        return "none"
    if last_sale_inferred and sale_streak_days >= PERFECT_STREAK_DAYS:
        return "perfect"
    if sale_count <= 0:
        return "quiet"
    rate = sale_count / compared_syncs
    if sale_count >= 3 and rate >= 0.5:
        return "hot"
    if sale_count >= 2 and rate >= 0.2:
        return "active"
    return "occasional"


def _row_get(row, key, index):
    if isinstance(row, sqlite3.Row):
        return row[key]
    return row[index]


def _guide_metrics_for_finish(card: dict, finish: int, guide: dict) -> dict[str, float | None]:
    from util.cardmarket_prices import parse_id_product

    url = cardmarket_url_for_finish(card, finish, guide)
    product_id = parse_id_product(url) if url else None
    entry = guide.get(product_id) if product_id is not None else None
    empty = {"avg": None, "avg1": None, "avg7": None, "avg30": None, "trend": None, "low": None}
    if not entry:
        return empty
    foil = int(finish) in (FINISH_FOIL, FINISH_ETCHED)
    suffix = "-foil" if foil else ""
    return {
        "avg": _positive_price(entry.get(f"avg{suffix}")),
        "avg1": _positive_price(entry.get(f"avg1{suffix}")),
        "avg7": _positive_price(entry.get(f"avg7{suffix}")),
        "avg30": _positive_price(entry.get(f"avg30{suffix}")),
        "trend": _positive_price(entry.get(f"trend{suffix}")),
        "low": _positive_price(entry.get(f"low{suffix}")),
    }


def _owned_finish_sql(conn: sqlite3.Connection) -> str | None:
    parts = []
    if table_exists(conn, "purchases"):
        parts.append("SELECT set_code, collector_number, finish FROM purchases")
    if table_exists(conn, "deck_cards"):
        parts.append(
            """
            SELECT set_code, collector_number, finish
            FROM deck_cards
            WHERE owned_qty > 0
              AND set_code IS NOT NULL
              AND collector_number IS NOT NULL
            """
        )
    if not parts:
        return None
    return " UNION ".join(parts)


def _card_column_sql(conn: sqlite3.Connection, column: str) -> str:
    columns = {
        row[1]
        for row in conn.execute("PRAGMA table_info(cards)").fetchall()
    }
    if column in columns:
        return f"cards.{column}"
    return f"NULL AS {column}"


def _owned_finish_rows(conn: sqlite3.Connection) -> list:
    owned_sql = _owned_finish_sql(conn)
    if not owned_sql or not table_exists(conn, "cards"):
        return []
    return conn.execute(
        f"""
        SELECT
            owned.set_code,
            owned.collector_number,
            owned.finish,
            {_card_column_sql(conn, "cardmarket_url")},
            {_card_column_sql(conn, "cardmarket_url_foil")},
            {_card_column_sql(conn, "has_nonfoil")},
            {_card_column_sql(conn, "has_foil")},
            {_card_column_sql(conn, "has_etched")}
        FROM ({owned_sql}) owned
        JOIN cards
          ON cards.set_code = owned.set_code
         AND cards.collector_number = owned.collector_number
        """
    ).fetchall()


def snapshot_owned_sale_averages(
    conn: sqlite3.Connection,
    *,
    synced_at: str | None = None,
    guide: dict | None = None,
) -> int:
    """Store changed Cardmarket sale averages for owned finishes and keep 50 syncs."""
    ensure_card_sale_snapshots_table(conn)
    if is_attached_table(conn, "card_sale_snapshots"):
        return 0
    if guide is None:
        from util.cardmarket_prices import load_price_guide_index

        try:
            guide = load_price_guide_index()
        except Exception:
            return 0
    stamp = synced_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    conn.execute(
        "INSERT OR IGNORE INTO card_sale_snapshot_syncs (synced_at) VALUES (?)",
        (stamp,),
    )
    previous_by_finish = _latest_sale_snapshots(conn)
    rows = []
    for row in _owned_finish_rows(conn):
        finish = int(_row_get(row, "finish", 2) or 0)
        set_code = str(_row_get(row, "set_code", 0)).upper()
        collector_number = str(_row_get(row, "collector_number", 1))
        card = {
            "cardmarket_url": _row_get(row, "cardmarket_url", 3),
            "cardmarket_url_foil": _row_get(row, "cardmarket_url_foil", 4),
            "has_nonfoil": _row_get(row, "has_nonfoil", 5),
            "has_foil": _row_get(row, "has_foil", 6),
            "has_etched": _row_get(row, "has_etched", 7),
        }
        metrics = _guide_metrics_for_finish(card, finish, guide)
        previous = previous_by_finish.get((set_code, collector_number, finish))
        if previous is not None and snapshot_metrics_unchanged(previous, metrics):
            continue
        rows.append((
            set_code,
            collector_number,
            finish,
            metrics["avg"],
            metrics["avg1"],
            metrics["avg7"],
            metrics["avg30"],
            metrics["trend"],
            metrics["low"],
            stamp,
        ))
    if rows:
        conn.executemany(
            """
            INSERT OR REPLACE INTO card_sale_snapshots (
                set_code, collector_number, finish,
                avg, avg1, avg7, avg30, trend, low, synced_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    prune_sale_snapshots(conn)
    invalidate_popularity_cache()
    return len(rows)


def _latest_sale_snapshots(conn: sqlite3.Connection) -> dict[tuple[str, str, int], dict]:
    latest: dict[tuple[str, str, int], dict] = {}
    if not table_exists(conn, "card_sale_snapshots"):
        return latest
    for row in conn.execute(
        """
        SELECT snapshots.set_code, snapshots.collector_number, snapshots.finish,
               snapshots.avg, snapshots.avg1, snapshots.avg7, snapshots.avg30,
               snapshots.trend, snapshots.low, snapshots.synced_at
        FROM card_sale_snapshots snapshots
        JOIN (
            SELECT set_code, collector_number, finish, MAX(synced_at) AS synced_at
            FROM card_sale_snapshots
            GROUP BY set_code, collector_number, finish
        ) newest
          ON newest.set_code = snapshots.set_code
         AND newest.collector_number = snapshots.collector_number
         AND newest.finish = snapshots.finish
         AND newest.synced_at = snapshots.synced_at
        """
    ):
        key = (
            str(_row_get(row, "set_code", 0)).upper(),
            str(_row_get(row, "collector_number", 1)),
            int(_row_get(row, "finish", 2) or 0),
        )
        latest[key] = {
            "avg": _row_get(row, "avg", 3),
            "avg1": _row_get(row, "avg1", 4),
            "avg7": _row_get(row, "avg7", 5),
            "avg30": _row_get(row, "avg30", 6),
            "trend": _row_get(row, "trend", 7),
            "low": _row_get(row, "low", 8),
            "syncedAt": _row_get(row, "synced_at", 9),
        }
    return latest


def latest_sale_avg1_map(conn: sqlite3.Connection) -> dict[tuple[str, str, int], float | None]:
    """Most recent stored Avg 1 day for each owned finish."""
    return {
        key: _positive_price(metrics.get("avg1"))
        for key, metrics in _latest_sale_snapshots(conn).items()
    }


def guide_avg1_for_finish(card, finish: int, guide: dict) -> float | None:
    return _guide_metrics_for_finish(card, finish, guide).get("avg1")


def _sale_metrics_as_of(
    conn: sqlite3.Connection,
    stamp: str,
) -> dict[tuple[str, str, int], dict]:
    metrics: dict[tuple[str, str, int], dict] = {}
    if not stamp or not table_exists(conn, "card_sale_snapshots"):
        return metrics
    for row in conn.execute(
        """
        SELECT snapshots.set_code, snapshots.collector_number, snapshots.finish,
               snapshots.avg1, snapshots.trend
        FROM card_sale_snapshots snapshots
        JOIN (
            SELECT set_code, collector_number, finish, MAX(synced_at) AS synced_at
            FROM card_sale_snapshots
            WHERE synced_at <= ?
            GROUP BY set_code, collector_number, finish
        ) newest
          ON newest.set_code = snapshots.set_code
         AND newest.collector_number = snapshots.collector_number
         AND newest.finish = snapshots.finish
         AND newest.synced_at = snapshots.synced_at
        """,
        (stamp,),
    ):
        key = (
            str(_row_get(row, "set_code", 0)).upper(),
            str(_row_get(row, "collector_number", 1)),
            int(_row_get(row, "finish", 2) or 0),
        )
        metrics[key] = {
            "avg1": _positive_price(_row_get(row, "avg1", 3)),
            "trend": _positive_price(_row_get(row, "trend", 4)),
        }
    return metrics


def _sale_snapshot_syncs_with_rows(conn: sqlite3.Connection) -> set[str]:
    if not table_exists(conn, "card_sale_snapshots"):
        return set()
    return {
        str(row[0])
        for row in conn.execute(
            "SELECT DISTINCT synced_at FROM card_sale_snapshots"
        ).fetchall()
        if row[0]
    }


def last_sale_day_metric_pairs(
    conn: sqlite3.Connection,
) -> dict[tuple[str, str, int], dict]:
    """Avg 1 day and Trend from the last collection sync that changed sale metrics."""
    syncs = _sale_snapshot_syncs(conn)
    if len(syncs) < 2:
        return {}
    stamps_with_rows = _sale_snapshot_syncs_with_rows(conn)
    current_index = len(syncs) - 1
    while current_index > 0 and syncs[current_index] not in stamps_with_rows:
        current_index -= 1
    if current_index < 1:
        return {}
    previous = _sale_metrics_as_of(conn, syncs[current_index - 1])
    current = _sale_metrics_as_of(conn, syncs[current_index])
    pairs: dict[tuple[str, str, int], dict] = {}
    for key in set(previous) | set(current):
        prev = previous.get(key) or {}
        curr = current.get(key) or {}
        pairs[key] = {
            "avg1Previous": prev.get("avg1"),
            "avg1Current": curr.get("avg1"),
            "trendPrevious": prev.get("trend"),
            "trendCurrent": curr.get("trend"),
        }
    return pairs


def prune_sale_snapshots(
    conn: sqlite3.Connection,
    *,
    max_syncs: int = MAX_SALE_SNAPSHOT_SYNCS,
) -> int:
    if not table_exists(conn, "card_sale_snapshots"):
        return 0
    if is_attached_table(conn, "card_sale_snapshots"):
        return 0
    syncs = list(reversed(_sale_snapshot_syncs(conn)))
    deleted = 0
    if len(syncs) > max_syncs:
        keep = syncs[:max_syncs]
        oldest_kept = keep[-1]
        placeholders = ", ".join("?" for _ in keep)
        if table_exists(conn, "card_sale_snapshot_syncs"):
            cursor = conn.execute(
                f"DELETE FROM card_sale_snapshot_syncs WHERE synced_at NOT IN ({placeholders})",
                keep,
            )
            deleted += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
        cursor = conn.execute(
            f"""
            DELETE FROM card_sale_snapshots
            WHERE synced_at NOT IN ({placeholders})
              AND synced_at != (
                SELECT MAX(previous.synced_at)
                FROM card_sale_snapshots previous
                WHERE previous.set_code = card_sale_snapshots.set_code
                  AND previous.collector_number = card_sale_snapshots.collector_number
                  AND previous.finish = card_sale_snapshots.finish
                  AND previous.synced_at < ?
              )
            """,
            [*keep, oldest_kept],
        )
        deleted += cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
    owned_sql = _owned_finish_sql(conn)
    if owned_sql:
        cursor = conn.execute(
            f"""
            DELETE FROM card_sale_snapshots
            WHERE NOT EXISTS (
                SELECT 1 FROM ({owned_sql}) owned
                WHERE owned.set_code = card_sale_snapshots.set_code
                  AND owned.collector_number = card_sale_snapshots.collector_number
                  AND owned.finish = card_sale_snapshots.finish
            )
            """
        )
        deleted += cursor.rowcount
    invalidate_popularity_cache()
    return deleted


def _snapshot_dict(row) -> dict:
    return {
        "avg": _row_get(row, "avg", 0),
        "avg1": _row_get(row, "avg1", 1),
        "avg7": _row_get(row, "avg7", 2),
        "avg30": _row_get(row, "avg30", 3),
        "trend": _row_get(row, "trend", 4),
        "low": _row_get(row, "low", 5),
        "syncedAt": _row_get(row, "synced_at", 6),
    }


def _history_point(snapshot: dict, *, sale_inferred_flag: bool) -> dict:
    return {
        "syncedAt": snapshot.get("syncedAt"),
        "avg": snapshot.get("avg"),
        "avg1": snapshot.get("avg1"),
        "avg7": snapshot.get("avg7"),
        "avg30": snapshot.get("avg30"),
        "trend": snapshot.get("trend"),
        "low": snapshot.get("low"),
        "saleInferred": sale_inferred_flag,
    }


def popularity_from_snapshots(snapshots: list[dict], *, include_changes: bool = False) -> dict:
    ordered = sorted(snapshots, key=lambda item: item.get("syncedAt") or "")
    compared = max(0, len(ordered) - 1)
    sale_count = 0
    last_sale_at = None
    last_sale_inferred = False
    sale_days = set()
    changes = []
    for index in range(1, len(ordered)):
        previous = ordered[index - 1]
        current = ordered[index]
        inferred = sale_inferred(previous, current)
        last_sale_inferred = inferred
        if inferred:
            sale_count += 1
            last_sale_at = current.get("syncedAt")
            sale_day = snapshot_local_day(current.get("syncedAt"))
            if sale_day is not None:
                sale_days.add(sale_day)
        if include_changes:
            changes.append({
                "syncedAt": current.get("syncedAt"),
                "saleInferred": inferred,
                "avg1": current.get("avg1"),
                "avg7": current.get("avg7"),
                "avg30": current.get("avg30"),
                "previousAvg1": previous.get("avg1"),
                "previousAvg7": previous.get("avg7"),
                "previousAvg30": previous.get("avg30"),
                "low": current.get("low"),
                "trend": current.get("trend"),
            })
    streak_days = sale_streak_days(
        sale_days,
        snapshot_local_day(ordered[-1].get("syncedAt")) if ordered else None,
        last_sale_inferred=last_sale_inferred,
    )
    payload = {
        "tier": popularity_tier(
            sale_count,
            compared,
            last_sale_inferred=last_sale_inferred,
            sale_streak_days=streak_days,
        ),
        "saleCount": sale_count,
        "comparedSyncs": compared,
        "observedSyncs": len(ordered),
        "lastSaleAt": last_sale_at,
        "lastSaleInferred": last_sale_inferred,
        "saleStreakDays": streak_days,
    }
    if include_changes:
        history = []
        previous = None
        for snapshot in ordered:
            inferred = bool(previous) and sale_inferred(previous, snapshot)
            history.append(_history_point(snapshot, sale_inferred_flag=inferred))
            previous = snapshot
        payload["history"] = history
        payload["recentChanges"] = list(reversed(changes))
        if ordered:
            latest = ordered[-1]
            payload["latest"] = {
                "avg": latest.get("avg"),
                "avg1": latest.get("avg1"),
                "avg7": latest.get("avg7"),
                "avg30": latest.get("avg30"),
                "trend": latest.get("trend"),
                "low": latest.get("low"),
                "syncedAt": latest.get("syncedAt"),
            }
    return payload


def _cache_token(conn: sqlite3.Connection) -> str:
    if not table_exists(conn, "card_sale_snapshots"):
        return "missing"
    row = conn.execute(
        "SELECT COUNT(*), MAX(synced_at) FROM card_sale_snapshots"
    ).fetchone()
    count = row[0] if not isinstance(row, sqlite3.Row) else row[0]
    latest = row[1] if not isinstance(row, sqlite3.Row) else row[1]
    sync_count = 0
    sync_latest = ""
    if table_exists(conn, "card_sale_snapshot_syncs"):
        sync_row = conn.execute(
            "SELECT COUNT(*), MAX(synced_at) FROM card_sale_snapshot_syncs"
        ).fetchone()
        sync_count = sync_row[0] if not isinstance(sync_row, sqlite3.Row) else sync_row[0]
        sync_latest = sync_row[1] if not isinstance(sync_row, sqlite3.Row) else sync_row[1]
    return f"{count or 0}:{latest or ''}:{sync_count or 0}:{sync_latest or ''}"


def load_popularity_map(conn: sqlite3.Connection) -> dict[str, dict]:
    ensure_card_sale_snapshots_table(conn)
    backfill_missing_snapshot_avg(conn)
    token = _cache_token(conn)
    cached = _POPULARITY_CACHE.get(token)
    if cached is not None:
        return cached
    result: dict[str, dict] = {}
    if token == "missing":
        _POPULARITY_CACHE[token] = result
        return result
    grouped: dict[str, list[dict]] = {}
    syncs = _sale_snapshot_syncs(conn)
    for row in conn.execute(
        """
        SELECT set_code, collector_number, finish, avg, avg1, avg7, avg30, trend, low, synced_at
        FROM card_sale_snapshots
        ORDER BY synced_at ASC
        """
    ):
        key = card_price_key(
            _row_get(row, "set_code", 0),
            _row_get(row, "collector_number", 1),
            _row_get(row, "finish", 2),
        )
        grouped.setdefault(key, []).append({
            "avg": _row_get(row, "avg", 3),
            "avg1": _row_get(row, "avg1", 4),
            "avg7": _row_get(row, "avg7", 5),
            "avg30": _row_get(row, "avg30", 6),
            "trend": _row_get(row, "trend", 7),
            "low": _row_get(row, "low", 8),
            "syncedAt": _row_get(row, "synced_at", 9),
        })
    for key, snapshots in grouped.items():
        result[key] = popularity_from_snapshots(expand_sale_snapshots(snapshots, syncs))
    _POPULARITY_CACHE.clear()
    _POPULARITY_CACHE[token] = result
    return result


def popularity_for_print(
    popularity_map: dict[str, dict],
    set_code: str,
    collector_number: str,
    finishes: tuple[int, ...] | list[int] | None = None,
) -> dict:
    ranked = []
    for finish in finishes if finishes is not None else (0, 1, 2):
        payload = popularity_map.get(card_price_key(set_code, collector_number, int(finish)))
        if payload:
            ranked.append(payload)
    if not ranked:
        return popularity_from_snapshots([])
    return max(
        ranked,
        key=lambda payload: (
            _TIER_RANK.get(str(payload.get("tier") or ""), 0),
            int(payload.get("saleCount") or 0),
            int(payload.get("comparedSyncs") or 0),
        ),
    )


def attach_print_popularity(
    conn: sqlite3.Connection,
    cards: list[dict],
) -> list[dict]:
    owned_cards = [card for card in cards if card.get("owned")]
    if not owned_cards:
        return cards
    popularity_map = load_popularity_map(conn)
    for card in owned_cards:
        card["popularity"] = popularity_for_print(
            popularity_map,
            card.get("setCode") or "",
            card.get("collectorNumber") or "",
        )
    return cards


def popularity_for_finish(
    conn: sqlite3.Connection,
    set_code: str,
    collector_number: str,
    finish: int,
    *,
    owned: bool,
    include_changes: bool = False,
) -> dict | None:
    if not owned:
        return None
    ensure_card_sale_snapshots_table(conn)
    backfill_missing_snapshot_avg(conn)
    if not table_exists(conn, "card_sale_snapshots"):
        return popularity_from_snapshots([], include_changes=include_changes)
    if include_changes:
        rows = conn.execute(
            """
            SELECT avg, avg1, avg7, avg30, trend, low, synced_at
            FROM card_sale_snapshots
            WHERE set_code = ? AND collector_number = ? AND finish = ?
            ORDER BY synced_at ASC
            """,
            (str(set_code).upper(), str(collector_number), int(finish)),
        ).fetchall()
        return popularity_from_snapshots(
            expand_sale_snapshots(
                [_snapshot_dict(row) for row in rows],
                _sale_snapshot_syncs(conn),
            ),
            include_changes=True,
        )
    return load_popularity_map(conn).get(
        card_price_key(set_code, collector_number, finish)
    ) or popularity_from_snapshots([])
