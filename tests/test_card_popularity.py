import sqlite3
import unittest
from pathlib import Path

import runpy

runpy.run_path(str(Path(__file__).resolve().with_name("_paths.py")))

from util.card_popularity import (  # noqa: E402
    backfill_missing_snapshot_avg,
    compact_unchanged_sale_snapshots,
    ensure_card_sale_snapshots_table,
    expand_sale_snapshots,
    load_popularity_map,
    popularity_for_finish,
    popularity_for_print,
    popularity_from_snapshots,
    popularity_tier,
    prune_sale_snapshots,
    sale_inferred,
    last_sale_day_metric_pairs,
    snapshot_owned_sale_averages,
)
from util.card_finishes import card_price_key  # noqa: E402


class CardPopularityTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE cards (
                set_code TEXT,
                collector_number TEXT,
                cardmarket_url TEXT,
                cardmarket_url_foil TEXT,
                has_nonfoil INTEGER,
                has_foil INTEGER,
                has_etched INTEGER
            );
            CREATE TABLE purchases (
                set_code TEXT,
                collector_number TEXT,
                finish INTEGER
            );
            """
        )
        ensure_card_sale_snapshots_table(self.conn)
        self.conn.execute(
            """
            INSERT INTO cards VALUES (
                'LTR', '1',
                'https://www.cardmarket.com/en/Magic/Products?idProduct=10',
                NULL, 1, 0, 0
            )
            """
        )
        self.conn.execute("INSERT INTO purchases VALUES ('LTR', '1', 0)")
        self.conn.execute(
            """
            INSERT INTO cards VALUES (
                'LTR', '2',
                'https://www.cardmarket.com/en/Magic/Products?idProduct=11',
                NULL, 1, 0, 0
            )
            """
        )

    def tearDown(self):
        self.conn.close()

    def test_sale_inferred_when_avg_changes(self):
        previous = {"avg1": 1.0, "avg7": 1.1, "avg30": 1.2, "low": 0.5, "trend": 1.1}
        current = {"avg1": 1.4, "avg7": 1.1, "avg30": 1.2, "low": 0.5, "trend": 1.1}
        self.assertTrue(sale_inferred(previous, current))

    def test_low_only_change_is_not_a_sale(self):
        previous = {"avg1": 1.0, "avg7": 1.1, "avg30": 1.2, "low": 0.5, "trend": 1.1}
        current = {"avg1": 1.0, "avg7": 1.1, "avg30": 1.2, "low": 0.2, "trend": 1.1}
        self.assertFalse(sale_inferred(previous, current))

    def test_trend_only_change_is_not_a_sale(self):
        previous = {"avg1": 1.0, "avg7": 1.1, "avg30": 1.2, "low": 0.5, "trend": 1.1}
        current = {"avg1": 1.0, "avg7": 1.1, "avg30": 1.2, "low": 0.5, "trend": 1.8}
        self.assertFalse(sale_inferred(previous, current))

    def test_print_popularity_uses_hottest_owned_finish(self):
        popularity_map = {
            card_price_key("LTR", "1", 0): {
                "tier": "quiet",
                "saleCount": 0,
                "comparedSyncs": 4,
            },
            card_price_key("LTR", "1", 1): {
                "tier": "hot",
                "saleCount": 3,
                "comparedSyncs": 4,
            },
        }
        payload = popularity_for_print(popularity_map, "LTR", "1", [0, 1])
        self.assertEqual(payload["tier"], "hot")

    def test_print_popularity_prefers_perfect_over_hot(self):
        popularity_map = {
            card_price_key("LTR", "1", 0): {
                "tier": "hot",
                "saleCount": 6,
                "comparedSyncs": 8,
            },
            card_price_key("LTR", "1", 1): {
                "tier": "perfect",
                "saleCount": 7,
                "comparedSyncs": 8,
            },
        }
        payload = popularity_for_print(popularity_map, "LTR", "1", [0, 1])
        self.assertEqual(payload["tier"], "perfect")

    def test_same_day_syncs_each_count_toward_the_window(self):
        guide = {10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=guide)
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:24:00Z", guide=guide)
        syncs = [
            row[0]
            for row in self.conn.execute(
                "SELECT synced_at FROM card_sale_snapshot_syncs ORDER BY synced_at"
            )
        ]
        stored = self.conn.execute("SELECT COUNT(*) FROM card_sale_snapshots").fetchone()[0]
        payload = popularity_for_finish(
            self.conn, "LTR", "1", 0, owned=True, include_changes=True,
        )
        self.assertEqual(syncs, ["2026-12-24T08:00:00Z", "2026-12-24T08:24:00Z"])
        self.assertEqual(stored, 1)
        self.assertEqual(payload["comparedSyncs"], 1)
        self.assertEqual(
            [point["syncedAt"] for point in payload["history"]],
            ["2026-12-24T08:00:00Z", "2026-12-24T08:24:00Z"],
        )
        self.assertEqual(payload["history"][1]["trend"], 2.0)

    def test_backfill_avg_when_other_metrics_match_latest(self):
        guide = {10: {"avg": 2.4, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-23T08:00:00Z", guide=guide)
        changed = {10: {"avg": 2.6, "avg1": 2.2, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=changed)
        self.conn.execute("UPDATE card_sale_snapshots SET avg = NULL")
        updated = backfill_missing_snapshot_avg(self.conn, guide=changed)
        avgs = [
            row[0]
            for row in self.conn.execute(
                "SELECT avg FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(updated, 1)
        self.assertEqual(avgs, [None, 2.6])

    def test_detail_payload_includes_full_history(self):
        payload = popularity_from_snapshots(
            [
                {"avg": 1.0, "avg1": 1.0, "avg7": 1.0, "avg30": 1.0, "trend": 1.1, "low": 0.8, "syncedAt": "2026-12-01T00:00:00Z"},
                {"avg": 1.2, "avg1": 1.4, "avg7": 1.0, "avg30": 1.0, "trend": 1.2, "low": 0.8, "syncedAt": "2026-12-02T00:00:00Z"},
            ],
            include_changes=True,
        )
        self.assertEqual(len(payload["history"]), 2)
        self.assertFalse(payload["history"][0]["saleInferred"])
        self.assertTrue(payload["history"][1]["saleInferred"])
        self.assertEqual(payload["history"][1]["avg"], 1.2)
        self.assertEqual(len(payload["recentChanges"]), 1)

    def test_first_snapshot_is_no_data(self):
        payload = popularity_from_snapshots([
            {"avg1": 1.0, "avg7": 1.0, "avg30": 1.0, "syncedAt": "2026-12-01T00:00:00Z"},
        ])
        self.assertEqual(payload["tier"], "none")
        self.assertEqual(payload["comparedSyncs"], 0)

    def _sale_history(self, days, *, last_sale=True, extra_same_day_quiet=False):
        snapshots = [{
            "avg1": 1.0,
            "avg7": 1.0,
            "avg30": 1.0,
            "syncedAt": "2026-12-01T08:00:00Z",
        }]
        price = 1.0
        for offset in range(days):
            price += 0.2
            day = 2 + offset
            snapshots.append({
                "avg1": price,
                "avg7": 1.0,
                "avg30": 1.0,
                "syncedAt": f"2026-12-{day:02d}T08:00:00Z",
            })
            if extra_same_day_quiet and offset == days - 2:
                snapshots.append({
                    "avg1": price,
                    "avg7": 1.0,
                    "avg30": 1.0,
                    "syncedAt": f"2026-12-{day:02d}T16:00:00Z",
                })
        if not last_sale:
            snapshots.append({
                "avg1": price,
                "avg7": 1.0,
                "avg30": 1.0,
                "syncedAt": f"2026-12-{2 + days:02d}T08:00:00Z",
            })
        return snapshots

    def test_perfect_streak_needs_last_sync_sale_and_seven_days(self):
        payload = popularity_from_snapshots(self._sale_history(7))
        self.assertEqual(payload["tier"], "perfect")
        self.assertEqual(payload["saleStreakDays"], 7)
        self.assertTrue(payload["lastSaleInferred"])

    def test_six_sale_days_stay_below_perfect(self):
        payload = popularity_from_snapshots(self._sale_history(6))
        self.assertNotEqual(payload["tier"], "perfect")
        self.assertEqual(payload["saleStreakDays"], 6)

    def test_perfect_streak_requires_the_last_sync_to_have_sold(self):
        payload = popularity_from_snapshots(self._sale_history(7, last_sale=False))
        self.assertNotEqual(payload["tier"], "perfect")
        self.assertEqual(payload["saleStreakDays"], 0)
        self.assertFalse(payload["lastSaleInferred"])

    def test_same_day_quiet_sync_does_not_break_a_sale_day_streak(self):
        payload = popularity_from_snapshots(
            self._sale_history(7, extra_same_day_quiet=True),
        )
        self.assertEqual(payload["tier"], "perfect")
        self.assertEqual(payload["saleStreakDays"], 7)

    def test_perfect_tier_outranks_hot(self):
        self.assertEqual(
            popularity_tier(7, 8, last_sale_inferred=True, sale_streak_days=7),
            "perfect",
        )
        self.assertEqual(popularity_tier(7, 8), "hot")

    def test_unchanged_sync_does_not_store_another_price_row(self):
        guide = {10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=guide)
        written = snapshot_owned_sale_averages(
            self.conn, synced_at="2026-12-25T08:00:00Z", guide=guide,
        )
        stored = [
            row[0]
            for row in self.conn.execute(
                "SELECT synced_at FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(written, 0)
        self.assertEqual(stored, ["2026-12-24T08:00:00Z"])

    def test_changed_sync_stores_a_new_price_row(self):
        first = {10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        second = {10: {"avg": 2.4, "avg1": 2.3, "avg7": 2.1, "avg30": 2.0, "trend": 2.2, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=first)
        written = snapshot_owned_sale_averages(
            self.conn, synced_at="2026-12-25T08:00:00Z", guide=second,
        )
        stored = [
            row[0]
            for row in self.conn.execute(
                "SELECT synced_at FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(written, 1)
        self.assertEqual(stored, ["2026-12-24T08:00:00Z", "2026-12-25T08:00:00Z"])

    def test_history_fills_missing_syncs_from_last_known_price(self):
        first = {10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        second = {10: {"avg": 3.0, "avg1": 3.0, "avg7": 2.5, "avg30": 2.2, "trend": 2.8, "low": 1.7}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=first)
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-25T08:00:00Z", guide=first)
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-26T08:00:00Z", guide=second)
        payload = popularity_for_finish(
            self.conn, "LTR", "1", 0, owned=True, include_changes=True,
        )
        self.assertEqual(
            [(point["syncedAt"], point["trend"]) for point in payload["history"]],
            [
                ("2026-12-24T08:00:00Z", 2.0),
                ("2026-12-25T08:00:00Z", 2.0),
                ("2026-12-26T08:00:00Z", 2.8),
            ],
        )
        mapped = load_popularity_map(self.conn)
        self.assertEqual(mapped[card_price_key("LTR", "1", 0)]["comparedSyncs"], 2)

    def test_expand_sale_snapshots_carries_last_known_price(self):
        expanded = expand_sale_snapshots(
            [
                {"trend": 2.0, "syncedAt": "2026-12-24T08:00:00Z"},
                {"trend": 2.8, "syncedAt": "2026-12-26T08:00:00Z"},
            ],
            [
                "2026-12-24T08:00:00Z",
                "2026-12-25T08:00:00Z",
                "2026-12-26T08:00:00Z",
            ],
        )
        self.assertEqual(
            [(point["syncedAt"], point["trend"]) for point in expanded],
            [
                ("2026-12-24T08:00:00Z", 2.0),
                ("2026-12-25T08:00:00Z", 2.0),
                ("2026-12-26T08:00:00Z", 2.8),
            ],
        )

    def test_compact_drops_repeated_unchanged_rows(self):
        self.conn.executemany(
            """
            INSERT INTO card_sale_snapshots (
                set_code, collector_number, finish, avg, avg1, avg7, avg30, trend, low, synced_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("LTR", "1", 0, 2.0, 2.0, 2.0, 2.0, 2.0, 1.5, "2026-12-24T08:00:00Z"),
                ("LTR", "1", 0, 2.0, 2.0, 2.0, 2.0, 2.0, 1.5, "2026-12-25T08:00:00Z"),
                ("LTR", "1", 0, 2.8, 2.6, 2.4, 2.2, 2.7, 1.6, "2026-12-26T08:00:00Z"),
            ],
        )
        deleted = compact_unchanged_sale_snapshots(self.conn)
        stored = [
            row[0]
            for row in self.conn.execute(
                "SELECT synced_at FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(deleted, 1)
        self.assertEqual(stored, ["2026-12-24T08:00:00Z", "2026-12-26T08:00:00Z"])

    def test_snapshot_keeps_owned_only_and_last_50_syncs(self):
        guide = {
            10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5},
            11: {"avg": 9.0, "avg1": 9.0, "avg7": 9.0, "avg30": 9.0, "trend": 9.0, "low": 8.0},
        }
        for index in range(52):
            snapshot_owned_sale_averages(
                self.conn,
                synced_at=f"2026-11-01T00:00:{index:02d}Z",
                guide=guide,
            )
        rows = self.conn.execute(
            "SELECT set_code, collector_number, synced_at FROM card_sale_snapshots"
        ).fetchall()
        self.assertTrue(rows)
        self.assertTrue(all(row["collector_number"] == "1" for row in rows))
        syncs = [
            row[0]
            for row in self.conn.execute(
                "SELECT synced_at FROM card_sale_snapshot_syncs ORDER BY synced_at"
            )
        ]
        self.assertEqual(len(syncs), 50)
        self.assertNotIn("2026-11-01T00:00:00Z", syncs)
        self.assertNotIn("2026-11-01T00:00:01Z", syncs)
        self.assertIn("2026-11-01T00:00:51Z", syncs)
        payload = popularity_for_finish(
            self.conn, "LTR", "1", 0, owned=True, include_changes=True,
        )
        self.assertEqual(payload["observedSyncs"], 50)
        self.assertEqual(payload["history"][0]["trend"], 2.0)

    def test_prune_drops_unowned_rows(self):
        self.conn.execute(
            """
            INSERT INTO card_sale_snapshots (
                set_code, collector_number, finish, avg1, avg7, avg30, trend, low, synced_at
            ) VALUES ('LTR', '2', 0, 1, 1, 1, 1, 1, '2026-12-01T00:00:00Z')
            """
        )
        prune_sale_snapshots(self.conn)
        leftover = self.conn.execute(
            "SELECT collector_number FROM card_sale_snapshots"
        ).fetchall()
        self.assertEqual(leftover, [])

    def test_last_sale_day_metric_pairs_reuse_unchanged_avg1(self):
        self.conn.executemany(
            "INSERT INTO card_sale_snapshot_syncs (synced_at) VALUES (?)",
            [
                ("2026-06-14T08:00:00Z",),
                ("2026-06-15T08:00:00Z",),
                ("2026-06-16T08:00:00Z",),
            ],
        )
        self.conn.executemany(
            """
            INSERT INTO card_sale_snapshots (
                set_code, collector_number, finish, avg1, trend, synced_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("LTR", "1", 0, 1.2, 3.0, "2026-06-14T08:00:00Z"),
                ("LTR", "2", 0, 4.0, 5.0, "2026-06-15T08:00:00Z"),
            ],
        )
        pairs = last_sale_day_metric_pairs(self.conn)
        self.assertEqual(pairs[("LTR", "1", 0)]["avg1Previous"], 1.2)
        self.assertEqual(pairs[("LTR", "1", 0)]["avg1Current"], 1.2)
        self.assertEqual(pairs[("LTR", "1", 0)]["trendCurrent"], 3.0)

    def test_last_sale_day_metric_pairs_skip_trailing_unchanged_sync(self):
        self.conn.executemany(
            "INSERT INTO card_sale_snapshot_syncs (synced_at) VALUES (?)",
            [
                ("2026-06-15T08:00:00Z",),
                ("2026-06-16T08:00:00Z",),
                ("2026-06-16T15:00:00Z",),
            ],
        )
        self.conn.executemany(
            """
            INSERT INTO card_sale_snapshots (
                set_code, collector_number, finish, avg1, trend, synced_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("LTR", "1", 0, 1.2, 3.0, "2026-06-15T08:00:00Z"),
                ("LTR", "1", 0, 2.5, 3.0, "2026-06-16T08:00:00Z"),
            ],
        )
        pairs = last_sale_day_metric_pairs(self.conn)
        self.assertEqual(pairs[("LTR", "1", 0)]["avg1Previous"], 1.2)
        self.assertEqual(pairs[("LTR", "1", 0)]["avg1Current"], 2.5)


if __name__ == "__main__":
    unittest.main()
