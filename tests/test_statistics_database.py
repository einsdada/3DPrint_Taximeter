"""Regression tests for persisted order records."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taximeter.domain.pricing import PriceCalculator
from taximeter.infrastructure.statistics_database import ORDER_SCHEMA_VERSION, StatisticsDatabase
from taximeter.infrastructure.profile_repository import load_template_defaults

PROFILE_DEFAULTS = load_template_defaults(ROOT / "data" / "material_profiles.template.jsonc")


class StatisticsDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="taximeter-db-tests-")
        self.addCleanup(self._tmp.cleanup)
        self.database = StatisticsDatabase(Path(self._tmp.name) / "orders.db")

    @staticmethod
    def make_result(expedited: bool = False):
        profile = {key: float(value) for key, value in PROFILE_DEFAULTS["PLA"].items()}
        return PriceCalculator().calculate(
            {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0},
            profile,
            expedited,
        )

    def make_item(self, order_no: str, *, expedited: bool = False) -> dict:
        return {
            "order_no": order_no,
            "order": {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0},
            "profile": {"power": 0.25},
            "material": "PLA",
            "color": "黑色",
            "note": "",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
            "result": self.make_result(expedited),
        }

    def insert_payload(self, order_no: str, payload: str) -> None:
        with closing(sqlite3.connect(self.database.path)) as db:
            with db:
                db.execute(
                    "INSERT OR REPLACE INTO orders(order_no, payload) VALUES (?, ?)",
                    (order_no, payload),
                )

    def test_legacy_record_without_expedited_flag_is_inferred_from_order_type(self) -> None:
        legacy = self.make_item("LEGACY-001", expedited=True)
        self.assertNotIn("is_expedited", legacy)
        self.database.save(legacy)

        loaded = self.database.load()

        self.assertEqual(len(loaded), 1)
        self.assertTrue(loaded[0]["is_expedited"])
        self.assertTrue(loaded[0]["result"].order_type.startswith("加急"))

    def test_save_with_previous_order_no_renames_atomically(self) -> None:
        self.database.save(self.make_item("ORDER-A"))
        renamed = self.make_item("ORDER-B")
        self.database.save(renamed, previous_order_no="ORDER-A")

        self.assertEqual([item["order_no"] for item in self.database.load()], ["ORDER-B"])

    def test_save_with_unchanged_order_no_keeps_single_record(self) -> None:
        item = self.make_item("ORDER-A")
        self.database.save(item)
        self.database.save(item, previous_order_no="ORDER-A")

        self.assertEqual([loaded["order_no"] for loaded in self.database.load()], ["ORDER-A"])

    def test_saved_record_includes_schema_version(self) -> None:
        self.database.save(self.make_item("ORDER-A"))
        with closing(sqlite3.connect(self.database.path)) as db:
            payload = db.execute("SELECT payload FROM orders WHERE order_no = ?", ("ORDER-A",)).fetchone()[0]
        self.assertEqual(json.loads(payload)["schema_version"], ORDER_SCHEMA_VERSION)

    def test_unversioned_legacy_record_is_loaded_and_upgraded_in_memory(self) -> None:
        legacy = self.make_item("LEGACY-V0", expedited=True)
        legacy["result"] = asdict(legacy["result"])
        self.assertNotIn("schema_version", legacy)
        self.insert_payload("LEGACY-V0", json.dumps(legacy, ensure_ascii=False))

        loaded = self.database.load()

        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["schema_version"], ORDER_SCHEMA_VERSION)
        self.assertEqual(loaded[0]["order_no"], "LEGACY-V0")
        self.assertTrue(loaded[0]["is_expedited"])

    def test_corrupt_record_is_skipped_reported_and_kept_in_database(self) -> None:
        self.database.save(self.make_item("GOOD-001"))
        self.insert_payload("BAD-001", "{not valid json")

        loaded = self.database.load()

        self.assertEqual([item["order_no"] for item in loaded], ["GOOD-001"])
        self.assertEqual(len(self.database.load_errors), 1)
        self.assertIn("BAD-001", self.database.load_errors[0])
        with closing(sqlite3.connect(self.database.path)) as db:
            count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        self.assertEqual(count, 2)

    def test_future_version_record_is_skipped_with_an_error(self) -> None:
        future = self.make_item("FUTURE-001")
        future["result"] = asdict(future["result"])
        future["schema_version"] = ORDER_SCHEMA_VERSION + 1
        self.insert_payload("FUTURE-001", json.dumps(future, ensure_ascii=False))

        loaded = self.database.load()

        self.assertEqual(loaded, [])
        self.assertEqual(len(self.database.load_errors), 1)
        self.assertIn("高于当前支持的版本", self.database.load_errors[0])

    def test_print_options_are_saved_and_loaded(self) -> None:
        item = self.make_item("PRINT-001")
        item["infill_percent"] = 35
        item["print_quality"] = "standard_016"

        self.database.save(item)
        loaded = self.database.load()[0]

        self.assertEqual(loaded["infill_percent"], 35)
        self.assertEqual(loaded["print_quality"], "standard_016")

    def test_legacy_record_without_print_options_loads_as_unrecorded(self) -> None:
        self.database.save(self.make_item("LEGACY-PRINT"))

        loaded = self.database.load()[0]

        self.assertIsNone(loaded["infill_percent"])
        self.assertIsNone(loaded["print_quality"])


class OrderNumberSequenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="taximeter-seq-tests-")
        self.addCleanup(self._tmp.cleanup)
        self.database = StatisticsDatabase(Path(self._tmp.name) / "orders.db")

    @staticmethod
    def make_item(order_no: str) -> dict:
        return {
            "order_no": order_no,
            "order": {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0},
            "profile": {"power": 0.25},
            "material": "PLA",
            "color": "黑色",
            "note": "",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:00:00",
            "result": StatisticsDatabaseTests.make_result(),
        }

    def test_next_order_no_starts_at_001_for_each_new_day(self) -> None:
        self.assertEqual(self.database.next_order_no("20260101"), "20260101-001")
        self.assertEqual(self.database.next_order_no("20260102"), "20260102-001")

    def test_next_order_no_does_not_reuse_deleted_serial(self) -> None:
        self.database.save(self.make_item("20260101-001"))
        self.database.save(self.make_item("20260101-002"))

        self.database.delete("20260101-002")

        self.assertEqual(self.database.next_order_no("20260101"), "20260101-003")

    def test_next_order_no_never_fills_gaps_left_by_deleted_orders(self) -> None:
        for serial in (1, 2, 3, 4):
            self.database.save(self.make_item(f"20260101-{serial:03d}"))

        self.database.delete("20260101-002")
        self.database.delete("20260101-004")

        self.assertEqual(self.database.next_order_no("20260101"), "20260101-005")

    def test_counter_survives_clear_and_database_reopen(self) -> None:
        self.database.save(self.make_item("20260101-001"))
        self.database.save(self.make_item("20260101-002"))

        self.database.clear()
        reopened = StatisticsDatabase(self.database.path)

        self.assertEqual(reopened.load(), [])
        self.assertEqual(reopened.next_order_no("20260101"), "20260101-003")

    def test_counter_is_seeded_from_existing_orders_of_legacy_database(self) -> None:
        legacy_path = Path(self._tmp.name) / "legacy.db"
        with closing(sqlite3.connect(legacy_path)) as db:
            with db:
                db.execute("CREATE TABLE orders (order_no TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                db.execute(
                    "INSERT INTO orders(order_no, payload) VALUES (?, ?)",
                    ("20260101-007", "{}"),
                )

        legacy = StatisticsDatabase(legacy_path)
        legacy.delete("20260101-007")

        self.assertEqual(legacy.next_order_no("20260101"), "20260101-008")

    def test_manually_saved_order_number_is_not_reused_after_deletion(self) -> None:
        self.database.save(self.make_item("20260101-010"))

        self.database.delete("20260101-010")

        self.assertEqual(self.database.next_order_no("20260101"), "20260101-011")

    def test_renaming_an_order_advances_the_counter(self) -> None:
        self.database.save(self.make_item("20260101-001"))

        self.database.save(self.make_item("20260101-005"), previous_order_no="20260101-001")

        self.assertEqual(self.database.next_order_no("20260101"), "20260101-006")

    def test_non_date_order_numbers_are_ignored_by_the_counter(self) -> None:
        self.database.save(self.make_item("CUSTOM-999"))
        self.database.save(self.make_item("20260101-1000"))

        self.assertEqual(self.database.next_order_no("20260101"), "20260101-1001")
        self.assertEqual(self.database.next_order_no("20260102"), "20260102-001")


if __name__ == "__main__":
    unittest.main()
