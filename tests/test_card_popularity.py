import sqlite3
import unittest
from pathlib import Path

import runpy

runpy.run_path(str(Path(__file__).resolve().with_name("_paths.py")))

from util.card_popularity import (  # noqa: E402
    backfill_missing_snapshot_avg,
    ensure_card_sale_snapshots_table,
    popularity_for_print,
    popularity_from_snapshots,
    prune_sale_snapshots,
    sale_inferred,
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

    def test_same_day_syncs_each_count_toward_the_window(self):
        guide = {10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=guide)
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:24:00Z", guide=guide)
        syncs = [
            row[0]
            for row in self.conn.execute(
                "SELECT DISTINCT synced_at FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(syncs, ["2026-12-24T08:00:00Z", "2026-12-24T08:24:00Z"])

    def test_backfill_avg_when_other_metrics_match_latest(self):
        guide = {10: {"avg": 2.4, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5}}
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-23T08:00:00Z", guide=guide)
        snapshot_owned_sale_averages(self.conn, synced_at="2026-12-24T08:00:00Z", guide=guide)
        self.conn.execute("UPDATE card_sale_snapshots SET avg = NULL")
        updated = backfill_missing_snapshot_avg(self.conn, guide=guide)
        avgs = [
            row[0]
            for row in self.conn.execute(
                "SELECT avg FROM card_sale_snapshots ORDER BY synced_at"
            )
        ]
        self.assertEqual(updated, 2)
        self.assertEqual(avgs, [2.4, 2.4])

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

    def test_snapshot_keeps_owned_only_and_last_30_syncs(self):
        guide = {
            10: {"avg": 2.0, "avg1": 2.0, "avg7": 2.0, "avg30": 2.0, "trend": 2.0, "low": 1.5},
            11: {"avg": 9.0, "avg1": 9.0, "avg7": 9.0, "avg30": 9.0, "trend": 9.0, "low": 8.0},
        }
        for index in range(32):
            snapshot_owned_sale_averages(
                self.conn,
                synced_at=f"2026-12-{index + 1:02d}T00:00:00Z",
                guide=guide,
            )
        rows = self.conn.execute(
            "SELECT set_code, collector_number, synced_at FROM card_sale_snapshots"
        ).fetchall()
        self.assertTrue(rows)
        self.assertTrue(all(row["collector_number"] == "1" for row in rows))
        syncs = {
            row[0]
            for row in self.conn.execute(
                "SELECT DISTINCT synced_at FROM card_sale_snapshots"
            )
        }
        self.assertEqual(len(syncs), 30)
        self.assertNotIn("2026-12-01T00:00:00Z", syncs)
        self.assertIn("2026-12-32T00:00:00Z", syncs)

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


if __name__ == "__main__":
    unittest.main()
