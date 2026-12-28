"""Tests for the pure statistics filtering/sorting helpers."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taximeter.application import statistics_service


def make_item(
    order_no: str,
    *,
    material: str = "PLA",
    color: str = "",
    infill_percent: int | None = None,
    print_quality: str | None = None,
    note: str = "",
    created_at: str = "2026-01-01T10:00:00",
    quote: float = 100.0,
    cost: float = 60.0,
    profit: float = 40.0,
) -> dict:
    item = {
        "order_no": order_no,
        "order": {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0},
        "material": material,
        "color": color,
        "note": note,
        "created_at": created_at,
        "updated_at": created_at,
        "result": SimpleNamespace(final_price=quote, actual_total=cost, profit=profit),
    }
    if infill_percent is not None:
        item["infill_percent"] = infill_percent
    if print_quality is not None:
        item["print_quality"] = print_quality
    return item


class StatisticsServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.items = [
            make_item("A-001", material="PLA", color="黑色", note="生日礼物", created_at="2026-01-10T10:00:00"),
            make_item(
                "B-002", material="PETG", color="白色", note="测试件",
                created_at="2026-02-10T10:00:00", quote=200.0, cost=100.0, profit=100.0,
            ),
        ]

    def test_filter_orders_by_query_material_and_date(self) -> None:
        self.assertEqual([item["order_no"] for item in statistics_service.filter_orders(self.items, query="礼物")], ["A-001"])
        self.assertEqual(
            [item["order_no"] for item in statistics_service.filter_orders(self.items, material="PETG")],
            ["B-002"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.filter_orders(
                self.items, start_date=date(2026, 2, 1), end_date=date(2026, 2, 28)
            )],
            ["B-002"],
        )

    def test_sort_orders_supports_every_tree_column(self) -> None:
        self.assertEqual(
            [item["order_no"] for item in statistics_service.sort_orders(self.items, "quote", reverse=True)],
            ["B-002", "A-001"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.sort_orders(self.items, "profit_rate")],
            ["A-001", "B-002"],
        )

    def test_filter_and_sort_by_print_options(self) -> None:
        items = [
            make_item("LEGACY"),
            make_item("HIGH-008-10", infill_percent=10, print_quality="high_008"),
            make_item("HIGH-012-15", infill_percent=15, print_quality="high_012"),
            make_item("STANDARD-016-40", infill_percent=40, print_quality="standard_016"),
            make_item("STANDARD-024-100", infill_percent=100, print_quality="standard_024"),
        ]

        self.assertEqual(
            [item["order_no"] for item in statistics_service.filter_orders(items, query="0.16mm 标准")],
            ["STANDARD-016-40"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.filter_orders(items, query="15%")],
            ["HIGH-012-15"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.filter_orders(items, query="0.24mm")],
            ["STANDARD-024-100"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.sort_orders(items, "infill")],
            ["LEGACY", "HIGH-008-10", "HIGH-012-15", "STANDARD-016-40", "STANDARD-024-100"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.sort_orders(items, "quality")],
            ["LEGACY", "HIGH-008-10", "HIGH-012-15", "STANDARD-016-40", "STANDARD-024-100"],
        )
        self.assertEqual(
            [item["order_no"] for item in statistics_service.sort_orders(items, "quality", reverse=True)],
            ["STANDARD-024-100", "STANDARD-016-40", "HIGH-012-15", "HIGH-008-10", "LEGACY"],
        )

    def test_summarize_orders_computes_totals_and_both_profit_rates(self) -> None:
        summary = statistics_service.summarize(self.items)
        self.assertEqual(summary["count"], 2)
        self.assertAlmostEqual(summary["total_quote"], 300.0)
        self.assertAlmostEqual(summary["total_cost"], 160.0)
        self.assertAlmostEqual(summary["total_profit"], 140.0)
        self.assertAlmostEqual(summary["overall_profit_rate"], 140.0 / 300.0)
        self.assertAlmostEqual(summary["average_profit_rate"], (0.4 + 0.5) / 2)

    def test_latest_order_no_uses_created_at_independent_of_list_sort(self) -> None:
        self.assertEqual(statistics_service.latest_order_no(self.items), "B-002")
        self.assertEqual(statistics_service.latest_order_no(list(reversed(self.items))), "B-002")
        self.assertEqual(statistics_service.latest_order_no([]), "")

    def test_relative_and_custom_date_bounds(self) -> None:
        today = date(2026, 3, 4)
        self.assertEqual(statistics_service.date_bounds("今天", "", "", today), (today, today))
        self.assertEqual(
            statistics_service.date_bounds("本月", "", "", today),
            (date(2026, 3, 1), today),
        )
        self.assertEqual(
            statistics_service.date_bounds("上月", "", "", today),
            (date(2026, 2, 1), date(2026, 2, 28)),
        )
        self.assertEqual(
            statistics_service.date_bounds("自定义", "2026-03-09", "2026-03-02", today),
            (date(2026, 3, 2), date(2026, 3, 9)),
        )
        self.assertEqual(statistics_service.date_bounds("自定义", "bad", "2026-03-02", today), (None, None))

    def test_paginate_slices_and_clamps_out_of_range_pages(self) -> None:
        orders = [{"order_no": str(index)} for index in range(5)]
        self.assertEqual(statistics_service.paginate(orders, 1, 2), (orders[0:2], 1, 3))
        self.assertEqual(statistics_service.paginate(orders, 3, 2), (orders[4:5], 3, 3))
        self.assertEqual(statistics_service.paginate(orders, 99, 2), (orders[4:5], 3, 3))
        self.assertEqual(statistics_service.paginate(orders, 0, 2), (orders[0:2], 1, 3))
        self.assertEqual(statistics_service.paginate([], 5, 2), ([], 1, 1))


if __name__ == "__main__":
    unittest.main()
