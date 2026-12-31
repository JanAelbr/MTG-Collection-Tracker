import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import runpy
import sys
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().with_name("_paths.py")))

from api.services import settings_service, storage_service  # noqa: E402
from util.app_tables import ensure_app_tables  # noqa: E402
from util.card_prices import CARD_PRICES_TABLE_SQL  # noqa: E402
from util.db_migrate import ensure_card_columns  # noqa: E402
from util.storage_tables import ensure_storage_tables  # noqa: E402


class StorageApiServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        ensure_storage_tables(self.conn)
        self.conn.execute(
            """
            CREATE TABLE cards (
                set_code TEXT,
                collector_number TEXT,
                name TEXT,
                art_style TEXT,
                image_uri TEXT,
                market_value REAL,
                market_value_foil REAL,
                cardmarket_url TEXT
            )
            """
        )
        ensure_card_columns(self.conn)
        ensure_app_tables(self.conn)
        self.conn.executescript(CARD_PRICES_TABLE_SQL)
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_create_update_delete_custom_location(self):
        created = storage_service.create_location(
            self.conn,
            label="Trade binder",
            description="Cards for trades",
        )
        self.assertTrue(created["slug"].startswith("custom:"))
        self.assertEqual(created["locationType"], "storage")
        self.assertFalse(created["isSystem"])
        self.assertTrue(created["canDelete"])

        updated = storage_service.update_location(
            self.conn,
            created["slug"],
            label="Trade box",
        )
        self.assertEqual(updated["label"], "Trade box")

        storage_service.delete_location(self.conn, created["slug"])
        locations = storage_service.list_locations(self.conn)
        slugs = [item["slug"] for item in locations]
        self.assertNotIn(created["slug"], slugs)

    def test_delete_storage_moves_or_removes_cards_and_keeps_the_last(self):
        from util.storage_tables import seed_storage_locations

        general = "storage:general"
        binder = storage_service.create_location(self.conn, label="Trade box")
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS purchases (
                purchase_id INTEGER PRIMARY KEY AUTOINCREMENT,
                set_code TEXT NOT NULL,
                collector_number TEXT NOT NULL,
                finish INTEGER NOT NULL,
                purchase_value REAL NOT NULL DEFAULT 0,
                UNIQUE (set_code, collector_number, finish)
            )
            """
        )
        self.conn.executemany(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("LTR", "1", 0, binder["slug"], 2.0),
                ("LTR", "2", 0, binder["slug"], 3.0),
            ],
        )
        self.conn.execute(
            "INSERT INTO purchases (set_code, collector_number, finish, purchase_value) VALUES ('LTR', '1', 0, 2)"
        )
        self.conn.execute(
            "INSERT INTO purchases (set_code, collector_number, finish, purchase_value) VALUES ('LTR', '2', 0, 3)"
        )
        self.conn.commit()

        with self.assertRaises(storage_service.StorageError):
            storage_service.delete_location(self.conn, binder["slug"])

        storage_service.delete_location(
            self.conn,
            binder["slug"],
            disposition="move",
            move_to=general,
        )
        moved = self.conn.execute(
            "SELECT COUNT(*) FROM card_instances WHERE location_slug = ?",
            (general,),
        ).fetchone()[0]
        self.assertEqual(moved, 2)
        self.assertIsNone(
            self.conn.execute(
                "SELECT 1 FROM storage_locations WHERE location_slug = ?",
                (binder["slug"],),
            ).fetchone()
        )

        doomed = storage_service.create_location(self.conn, label="Bulk box")
        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '1', 0, ?, 2)
            """,
            (doomed["slug"],),
        )
        self.conn.commit()
        storage_service.delete_location(self.conn, doomed["slug"], disposition="delete")
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM card_instances WHERE set_code = 'LTR' AND collector_number = '1'"
            ).fetchone()[0],
            1,
        )
        self.assertIsNotNone(
            self.conn.execute(
                "SELECT 1 FROM purchases WHERE set_code = 'LTR' AND collector_number = '1'"
            ).fetchone()
        )

        only = storage_service.create_location(self.conn, label="Only extra")
        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '9', 0, ?, 1)
            """,
            (only["slug"],),
        )
        self.conn.execute(
            "INSERT INTO purchases (set_code, collector_number, finish, purchase_value) VALUES ('LTR', '9', 0, 1)"
        )
        self.conn.commit()
        manual = [
            item for item in storage_service.list_locations(self.conn)
            if item["locationType"] != "deck"
        ]
        for item in manual:
            if item["slug"] == general:
                continue
            storage_service.delete_location(
                self.conn,
                item["slug"],
                disposition="delete",
            )
        last = [
            item for item in storage_service.list_locations(self.conn)
            if item["locationType"] != "deck"
        ]
        self.assertEqual(len(last), 1)
        self.assertFalse(last[0]["canDelete"])
        with self.assertRaises(storage_service.StorageError):
            storage_service.delete_location(self.conn, last[0]["slug"], disposition="delete")
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM card_instances WHERE collector_number = '9'").fetchone()[0],
            0,
        )
        self.assertIsNone(
            self.conn.execute(
                "SELECT 1 FROM purchases WHERE collector_number = '9'"
            ).fetchone()
        )

        seed_storage_locations(self.conn)
        slugs = {item["slug"] for item in storage_service.list_locations(self.conn)}
        self.assertNotIn("binder:ltr-black", slugs)
        self.assertIn(general, slugs)

    def test_storage_breakdown_aggregates_value_and_mix(self):
        from unittest.mock import patch

        from util.db_migrate import ensure_card_columns

        ensure_card_columns(self.conn)
        general = next(
            loc for loc in storage_service.list_locations(self.conn)
            if loc["slug"] == "storage:general"
        )
        binder = storage_service.create_location(
            self.conn,
            label="LTR binder",
            location_type="binder",
        )
        self.conn.execute(
            """
            INSERT INTO cards (
                set_code, collector_number, name, art_style, image_uri,
                market_value, market_value_foil, cardmarket_url
            ) VALUES
                ('LTR', '1', 'Card A', 'Showcase', '', 10.0, 20.0, NULL),
                ('LTR', '2', 'Card B', '', '', 5.0, NULL, NULL)
            """
        )
        self.conn.executemany(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                ("LTR", "1", 0, general["slug"], 4.0),
                ("LTR", "1", 1, binder["slug"], 8.0),
                ("LTR", "2", 0, general["slug"], 2.0),
            ],
        )
        self.conn.commit()

        def fake_price(_url, finish, _strategy, **_kwargs):
            return 20.0 if int(finish) == 1 else 10.0

        with patch("api.services.storage_service.price_from_strategy", side_effect=fake_price):
            result = storage_service.get_storage_breakdown(
                self.conn,
                general["slug"],
                price_strategy="trend",
            )
            binder_result = storage_service.get_storage_breakdown(
                self.conn,
                binder["slug"],
                price_strategy="trend",
            )

        totals = result["totals"]
        self.assertEqual(result["location"]["slug"], general["slug"])
        self.assertEqual(totals["copies"], 2)
        self.assertEqual(totals["uniquePrints"], 2)
        self.assertEqual(totals["current"], 20.0)
        self.assertEqual(totals["invested"], 6.0)
        self.assertNotIn("byType", result)
        self.assertNotIn("byLocation", result)
        self.assertTrue(result["byFinish"])
        self.assertEqual(result["bySet"][0]["setCode"], "LTR")
        self.assertEqual(result["byArtStyle"][0]["artStyle"], "Showcase")
        self.assertEqual(result["byArtStyle"][0]["copies"], 1)
        self.assertEqual(len(result["topCards"]), 2)
        self.assertEqual(binder_result["totals"]["copies"], 1)

    def test_daily_breakdown_snapshot_save_list_get_delete(self):
        from unittest.mock import patch

        from util.db_migrate import ensure_card_columns
        from util.storage_tables import seed_storage_locations

        seed_storage_locations(self.conn)
        ensure_card_columns(self.conn)
        general = storage_service.get_location(self.conn, "storage:general")
        self.conn.execute(
            """
            INSERT INTO cards (
                set_code, collector_number, name, art_style, image_uri,
                market_value, market_value_foil, cardmarket_url
            ) VALUES ('LTR', '1', 'Card A', '', '', 10.0, 20.0, NULL)
            """
        )
        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '1', 0, ?, 4.0)
            """,
            (general["slug"],),
        )
        self.conn.commit()

        with patch("api.services.storage_service.price_from_strategy", return_value=10.0):
            first = storage_service.save_daily_breakdown(
                self.conn,
                price_strategy="trend",
                note="Morning",
            )
            second = storage_service.save_daily_breakdown(
                self.conn,
                price_strategy="trend",
                note="Evening",
            )
            skipped = storage_service.save_daily_breakdown(
                self.conn,
                price_strategy="trend",
                note="Night",
                skip_if_unchanged=True,
            )

        self.assertEqual(first["snapshotDate"], second["snapshotDate"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["note"], "Evening")
        self.assertTrue(skipped.get("unchanged"))
        self.assertEqual(skipped["note"], "Evening")
        listed = storage_service.list_breakdown_snapshots(self.conn)
        self.assertEqual(len(listed), 1)

        frozen = storage_service.get_breakdown_snapshot(self.conn, second["id"])
        self.assertGreaterEqual(len(frozen["locations"]), 1)
        self.assertIn("stats", frozen)
        general_row = next(
            loc for loc in frozen["locations"] if loc["slug"] == general["slug"]
        )
        self.assertEqual(general_row["totals"]["copies"], 1)
        self.assertEqual(general_row["totals"]["current"], 10.0)

        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '1', 0, ?, 4.0)
            """,
            (general["slug"],),
        )
        self.conn.commit()
        reread = storage_service.get_breakdown_snapshot(self.conn, second["id"])
        general_again = next(
            loc for loc in reread["locations"] if loc["slug"] == general["slug"]
        )
        self.assertEqual(general_again["totals"]["copies"], 1)

        storage_service.delete_breakdown_snapshot(self.conn, second["id"])
        self.assertEqual(storage_service.list_breakdown_snapshots(self.conn), [])
        with self.assertRaises(storage_service.StorageError):
            storage_service.get_breakdown_snapshot(self.conn, second["id"])

    def test_breakdown_history_tracks_set_storage_and_art_style(self):
        history = storage_service.compact_breakdown_history(
            [
            {
                "id": 1,
                "snapshotDate": "2026-08-01",
                "locations": [
                    {
                        "slug": "storage:general",
                        "label": "General",
                        "totals": {"copies": 2, "current": 20.0},
                        "bySet": [{"setCode": "LTR", "copies": 2, "current": 20.0}],
                    },
                    {
                        "slug": "binder:ltr",
                        "label": "LTR binder",
                        "totals": {"copies": 1, "current": 15.0},
                        "bySet": [{"setCode": "LTR", "copies": 1, "current": 15.0}],
                        "byArtStyle": [{"artStyle": "Showcase", "copies": 1, "current": 15.0}],
                    },
                ],
            },
            {
                "id": 2,
                "snapshotDate": "2026-08-15",
                "locations": [
                    {
                        "slug": "storage:general",
                        "label": "General",
                        "totals": {"copies": 3, "current": 24.0},
                        "bySet": [{"setCode": "LTR", "copies": 3, "current": 24.0}],
                    },
                    {
                        "slug": "binder:ltr",
                        "label": "LTR binder",
                        "totals": {"copies": 2, "current": 40.0},
                        "bySet": [{"setCode": "LTR", "copies": 1, "current": 20.0}],
                        "byArtStyle": [{"artStyle": "Showcase", "copies": 2, "current": 40.0}],
                    },
                ],
            },
        ],
            set_names={"LTR": "The Lord of the Rings"},
        )
        self.assertTrue(history["hasArtStyles"])
        self.assertEqual([point["date"] for point in history["points"]], ["2026-08-01", "2026-08-15"])
        self.assertEqual(history["points"][0]["copies"], 3)
        self.assertEqual(history["points"][1]["current"], 64.0)
        self.assertEqual(history["points"][1]["sets"][0]["copies"], 4)
        self.assertEqual(history["points"][1]["sets"][0]["label"], "The Lord of the Rings")
        self.assertEqual(history["points"][1]["artStyles"][0]["id"], "Showcase")
        self.assertEqual(history["points"][1]["artStyles"][0]["current"], 40.0)

    def test_breakdown_history_prefers_saved_collection_stats(self):
        history = storage_service.compact_breakdown_history(
            [
                {
                    "id": 1,
                    "snapshotDate": "2026-09-01",
                    "locations": [
                        {
                            "slug": "storage:general",
                            "label": "General",
                            "totals": {"copies": 1, "current": 5.0},
                            "bySet": [{"setCode": "LTR", "copies": 1, "current": 5.0}],
                        },
                    ],
                    "stats": {
                        "ownedCount": 9,
                        "current": 88.0,
                        "setBreakdown": [
                            {"setCode": "LTR", "count": 4, "current": 40.0},
                            {"setCode": "MH3", "count": 5, "current": 48.0},
                        ],
                        "artStyles": [
                            {"setCode": "LTR", "artStyle": "Showcase", "count": 2, "current": 30.0},
                            {"setCode": "LTR", "artStyle": "Borderless", "count": 1, "current": 20.0},
                            {"setCode": "MH3", "artStyle": "Showcase", "count": 1, "current": 10.0},
                        ],
                    },
                },
            ],
            set_names={"LTR": "The Lord of the Rings", "MH3": "Modern Horizons 3"},
        )
        point = history["points"][0]
        self.assertEqual(point["copies"], 9)
        self.assertEqual(point["current"], 88.0)
        self.assertEqual([row["id"] for row in point["sets"]], ["MH3", "LTR"])
        self.assertEqual(point["sets"][0]["label"], "Modern Horizons 3")
        showcase = next(row for row in point["artStyles"] if row["id"] == "LTR|Showcase")
        self.assertEqual(showcase["label"], "LTR Showcase")
        self.assertEqual(showcase["copies"], 2)
        self.assertEqual(showcase["current"], 30.0)
        mh3_showcase = next(row for row in point["artStyles"] if row["id"] == "MH3|Showcase")
        self.assertEqual(mh3_showcase["current"], 10.0)
        self.assertTrue(history["hasArtStyles"])

    def test_create_custom_binder(self):
        created = storage_service.create_location(
            self.conn,
            label="Modern trades",
            description="Cards for trade nights",
            location_type="binder",
        )
        self.assertTrue(created["slug"].startswith("binder:custom:"))
        self.assertEqual(created["locationType"], "binder")
        self.assertTrue(created["isCustom"])
        self.assertTrue(created["canDelete"])

    def test_delete_instance_updates_location(self):
        general = storage_service.get_location(self.conn, "storage:general")
        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '1', 0, ?, 1.0)
            """,
            (general["slug"],),
        )
        self.conn.commit()

        payload = storage_service.list_location_cards(
            self.conn,
            general["slug"],
            price_strategy="trend",
        )
        self.assertEqual(payload["totalCopies"], 1)
        self.assertTrue(payload["cards"][0]["owned"])
        self.assertIn("tier", payload["cards"][0]["popularity"])
        instance_id = payload["cards"][0]["instanceIds"][0]

        storage_service.delete_instance(self.conn, instance_id)
        payload = storage_service.list_location_cards(
            self.conn,
            general["slug"],
            price_strategy="trend",
        )
        self.assertEqual(payload["totalCopies"], 0)

    def test_default_price_strategy(self):
        settings = settings_service.get_settings(self.conn)
        self.assertEqual(settings["priceStrategy"], "trend")
        self.assertIsNone(settings["favoritesCardsPriceStrategy"])
        self.assertIsNone(settings["favoritesArtStylesPriceStrategy"])
        self.assertIsNone(settings["sellPriceStrategy"])
        self.assertGreater(len(settings["priceStrategies"]), 0)
        self.assertEqual(settings["pageSize"], 25)
        self.assertEqual(settings["pageSizeOptions"], [25, 50, 100])

    def test_get_settings_without_row_factory(self):
        self.conn.execute(
            "INSERT INTO user_settings (key, value) VALUES (?, ?)",
            ("favorite_sets", '["ltr"]'),
        )
        self.conn.commit()
        plain = sqlite3.connect(self.db_path)
        try:
            settings = settings_service.get_settings(plain)
            self.assertEqual(settings["priceStrategy"], "trend")
            self.assertEqual(settings["favoriteSets"], ["LTR"])
        finally:
            plain.close()

    def test_favorites_price_strategy_overrides(self):
        updated = settings_service.update_settings(
            self.conn,
            favorites_cards_price_strategy="avg",
            favorites_art_styles_price_strategy="low",
        )
        self.assertEqual(updated["favoritesCardsPriceStrategy"], "avg")
        self.assertEqual(updated["favoritesArtStylesPriceStrategy"], "low")
        self.assertEqual(updated["priceStrategy"], "trend")

        settings = settings_service.get_settings(self.conn)
        self.assertEqual(settings["favoritesCardsPriceStrategy"], "avg")
        self.assertEqual(settings["favoritesArtStylesPriceStrategy"], "low")

    def test_sell_price_strategy_override(self):
        updated = settings_service.update_settings(
            self.conn,
            sell_price_strategy="avg7",
        )
        self.assertEqual(updated["sellPriceStrategy"], "avg7")
        self.assertEqual(updated["priceStrategy"], "trend")

        settings = settings_service.get_settings(self.conn)
        self.assertEqual(settings["sellPriceStrategy"], "avg7")

    def test_page_size_setting(self):
        updated = settings_service.update_settings(self.conn, page_size=100)
        self.assertEqual(updated["pageSize"], 100)

        settings = settings_service.get_settings(self.conn)
        self.assertEqual(settings["pageSize"], 100)

        with self.assertRaises(settings_service.SettingsError):
            settings_service.update_settings(self.conn, page_size=75)

    def test_assert_location_assignable_rejects_deck(self):
        self.conn.execute(
            """
            INSERT INTO storage_locations (
                location_slug, label, location_type, sort_order, description, is_system
            ) VALUES ('deck:sample', 'Sample', 'deck', 10, '', 1)
            """
        )
        self.conn.commit()
        with self.assertRaises(storage_service.StorageError) as ctx:
            storage_service.assert_location_assignable(self.conn, "deck:sample")
        self.assertIn("deck ownership", ctx.exception.message.lower())

        ok = storage_service.assert_location_assignable(self.conn, "storage:general")
        self.assertEqual(ok["slug"], "storage:general")

    def test_delete_instance_rejects_deck_storage(self):
        self.conn.execute(
            """
            INSERT INTO storage_locations (
                location_slug, label, location_type, sort_order, description, is_system
            ) VALUES ('deck:sample', 'Sample', 'deck', 10, '', 1)
            """
        )
        self.conn.execute(
            """
            INSERT INTO card_instances (
                set_code, collector_number, finish, location_slug, purchase_value
            ) VALUES ('LTR', '1', 0, 'deck:sample', 1.0)
            """
        )
        self.conn.commit()
        instance_id = self.conn.execute(
            "SELECT instance_id FROM card_instances LIMIT 1"
        ).fetchone()[0]
        with self.assertRaises(storage_service.StorageError):
            storage_service.delete_instance(self.conn, instance_id)

    def _insert_snapshot(self, snapshot_date, *, note=""):
        payload = json.dumps({
            "snapshotDate": snapshot_date,
            "locations": [],
            "stats": {"ownedCount": 1, "current": 1.0, "invested": 1.0, "profit": 0.0},
        })
        self.conn.execute(
            """
            INSERT INTO storage_breakdown_snapshots (
                snapshot_date, created_at, note, price_strategy, payload_json
            ) VALUES (?, ?, ?, 'trend', ?)
            """,
            (snapshot_date, f"{snapshot_date}T00:00:00Z", note or None, payload),
        )
        self.conn.commit()

    def test_select_keep_ids_keeps_daily_window_weekly_tail_and_oldest(self):
        as_of = date(2026, 9, 14)
        rows = []
        for offset in range(19, -1, -1):
            day = as_of - timedelta(days=offset)
            rows.append({"id": 20 - offset, "snapshotDate": day.isoformat(), "note": ""})
        keep = storage_service.select_breakdown_snapshot_ids_to_keep(rows, as_of=as_of)
        daily = {
            item["id"]
            for item in rows
            if (as_of - date.fromisoformat(item["snapshotDate"])).days < 14
        }
        self.assertTrue(daily.issubset(keep))
        self.assertIn(rows[0]["id"], keep)
        self.assertIn(rows[-1]["id"], keep)
        self.assertLess(len(keep), len(rows))
        dropped = [item["snapshotDate"] for item in rows if item["id"] not in keep]
        self.assertTrue(dropped)
        self.assertTrue(all(
            (as_of - date.fromisoformat(day)).days >= 14
            for day in dropped
        ))

    def test_select_keep_ids_uses_monthly_close_for_old_tail(self):
        as_of = date(2026, 9, 14)
        rows = [
            {"id": 1, "snapshotDate": "2025-12-01", "note": ""},
            {"id": 2, "snapshotDate": "2025-12-15", "note": ""},
            {"id": 3, "snapshotDate": "2026-01-02", "note": ""},
            {"id": 4, "snapshotDate": "2026-01-20", "note": ""},
            {"id": 5, "snapshotDate": "2026-09-14", "note": ""},
        ]
        keep = storage_service.select_breakdown_snapshot_ids_to_keep(rows, as_of=as_of)
        self.assertEqual(keep, {1, 2, 4, 5})

    def test_select_keep_ids_keeps_noted_and_endpoints(self):
        as_of = date(2026, 9, 14)
        rows = [
            {"id": 1, "snapshotDate": "2025-06-01", "note": ""},
            {"id": 2, "snapshotDate": "2025-06-10", "note": "spike"},
            {"id": 3, "snapshotDate": "2025-06-30", "note": ""},
            {"id": 4, "snapshotDate": "2026-09-14", "note": ""},
        ]
        keep = storage_service.select_breakdown_snapshot_ids_to_keep(rows, as_of=as_of)
        self.assertEqual(keep, {1, 2, 3, 4})

    def test_prune_breakdown_snapshots_deletes_intermediary_rows(self):
        as_of = date(2026, 9, 14)
        for offset in range(19, -1, -1):
            self._insert_snapshot((as_of - timedelta(days=offset)).isoformat())
        before = storage_service.list_breakdown_snapshots(self.conn)
        self.assertEqual(len(before), 20)
        result = storage_service.prune_breakdown_snapshots(self.conn, as_of=as_of)
        after = storage_service.list_breakdown_snapshots(self.conn)
        self.assertEqual(result["kept"] + result["deleted"], 20)
        self.assertEqual(len(after), result["kept"])
        self.assertGreater(result["deleted"], 0)
        dates = sorted(item["snapshotDate"] for item in after)
        self.assertEqual(dates[-1], "2026-09-14")
        self.assertEqual(dates[0], (as_of - timedelta(days=19)).isoformat())


if __name__ == "__main__":
    unittest.main()
