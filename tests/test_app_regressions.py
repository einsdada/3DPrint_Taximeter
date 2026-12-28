"""Regression tests for quote invalidation, editing state, and profile persistence."""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taximeter.infrastructure import profile_repository
from taximeter.infrastructure.profile_repository import load_template_defaults
from taximeter.application import statistics_service
from taximeter import __version__
from taximeter.presentation import main_window
from taximeter.presentation.views.date_picker_dialog import DatePickerDialog

TEMPLATE = ROOT / "data" / "material_profiles.template.jsonc"
PROFILE_DEFAULTS = load_template_defaults(TEMPLATE)


class HiddenAppTestCase(unittest.TestCase):
    """Create the real app with its data files redirected to a temporary directory."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="taximeter-tests-")
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name) / "data"
        self.data_dir.mkdir()
        self.template_path = self.data_dir / "material_profiles.template.jsonc"
        self.config_path = self.data_dir / "material_profiles.json"
        shutil.copy2(TEMPLATE, self.template_path)
        self.prepare_data()
        self._patchers = [
            patch.object(main_window, "DATA_DIR", self.data_dir),
            patch.object(main_window.PriceCalculatorApp, "deiconify", lambda self: None),
        ]
        for patcher in self._patchers:
            patcher.start()
        self.addCleanup(self._stop_patchers)
        self.app = main_window.PriceCalculatorApp()
        self.addCleanup(self.app.destroy)
        self.alerts: list[tuple[str, str]] = []
        self.app.show_centered_alert = lambda title, message: self.alerts.append((title, message))
        # Drain startup warnings (for example, the broken-config notice) now that
        # alerts are captured instead of opening a modal window.
        self.app.update_idletasks()

    def _stop_patchers(self) -> None:
        for patcher in reversed(self._patchers):
            patcher.stop()

    def prepare_data(self) -> None:
        """Hook for tests that need files to exist before the app starts."""

    def fill_quote(self, *, hours: str = "10", weight: str = "100", expedited: bool = False) -> None:
        app = self.app
        app.order_vars["plates"].set("1")
        app.order_vars["other_fee"].set("0")
        app.order_vars["hours"].set(hours)
        app.order_vars["weight"].set(weight)
        app.order_color.set("黑色")
        app.additional_note.set("")
        app.is_expedited.set(expedited)
        app.calculate()
        self.assertIsNotNone(app.last_quote, self.alerts)

    def add_current_quote(self) -> dict:
        self.app.generate_order_no()
        self.app.add_to_statistics()
        self.assertTrue(self.app.statistics_orders)
        return self.app.statistics_orders[-1]

    def start_editing(self, item: dict) -> None:
        self.app._selected_statistics_item = lambda: item
        self.app.edit_selected_statistics()

    def tree_iid_for(self, order_no: str) -> str:
        for iid in self.app.statistics_tree.get_children():
            if self.app.statistics_tree.item(iid, "values")[0] == order_no:
                return iid
        self.fail(f"Treeview row not found for {order_no}")


class QuoteInvalidationTests(HiddenAppTestCase):
    def test_changing_price_input_invalidates_quote_before_add(self) -> None:
        self.fill_quote()
        self.app.generate_order_no()
        self.app.add_to_statistics()
        self.assertEqual(len(self.app.statistics_orders), 1)

        self.app.order_vars["hours"].set("11")

        self.assertIsNone(self.app.last_quote)
        self.assertEqual(self.app.result_vars["final_price"].get(), "—")
        self.assertIn("重新计算", self.app.statistics_notice.get())
        self.app.add_to_statistics()
        self.assertEqual(len(self.app.statistics_orders), 1)
        self.assertEqual(self.alerts[-1][0], "请先计算报价")
        self.assertIsNone(self.app.editing_order_no)

    def test_changing_profile_invalidates_quote(self) -> None:
        self.fill_quote()
        self.app.profile_vars["quote_material"].set("0.20")
        try:
            self.assertIsNone(self.app.last_quote)
        finally:
            self.app.profile_vars["quote_material"].set("0.15")


class VersionDisplayTests(HiddenAppTestCase):
    def test_window_title_shows_the_app_version(self) -> None:
        self.assertEqual(self.app.title(), f"3D 打印代打计价器 V{__version__}")


class MaterialOptionTests(HiddenAppTestCase):
    def test_statistics_material_filter_tracks_added_and_deleted_materials(self) -> None:
        self.app.statistics_material_filter.set("PLA")
        self.app.apply_statistics_filter()
        self.assertEqual(self.app.statistics_material_filter.get(), "PLA")

        self.app.ask_centered_text = lambda *args, **kwargs: "ABS"
        self.app._add_material()
        values = tuple(self.app.statistics_material_combo.cget("values"))
        self.assertIn("ABS", values)
        self.assertEqual(self.app.statistics_material_filter.get(), "PLA")

        self.app.statistics_material_filter.set("ABS")
        self.app.apply_statistics_filter()
        self.app.ask_centered_confirm = lambda *args, **kwargs: True
        self.app._delete_material()
        values = tuple(self.app.statistics_material_combo.cget("values"))
        self.assertNotIn("ABS", values)
        self.assertEqual(self.app.statistics_material_filter.get(), "全部耗材")


class ProfileInputValidationTests(HiddenAppTestCase):
    def test_negative_setting_is_rejected_and_blocks_quote(self) -> None:
        self.app.profile_vars["quote_material"].set("-1")
        self.assertEqual(self.app.profiles["PLA"]["quote_material"], "0.15")
        self.assertIn("不能为负数", self.app.profile_validation_notice.get())
        self.assertIsNotNone(self.app._profile_input_error)
        stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["PLA"]["quote_material"], "0.15")

        self.app.order_color.set("黑色")
        self.app.order_vars["hours"].set("10")
        self.app.order_vars["weight"].set("100")
        self.app.order_vars["plates"].set("1")
        self.app.order_vars["other_fee"].set("0")
        self.app.calculate()
        self.assertIsNone(self.app.last_quote)
        self.assertEqual(self.alerts[-1][0], "耗材参数无效")

        self.app.profile_vars["quote_material"].set("0.16")
        self.assertIsNone(self.app._profile_input_error)
        self.assertEqual(self.app.profile_validation_notice.get(), "")
        self.assertEqual(self.app.profiles["PLA"]["quote_material"], "0.16")
        self.app._flush_pending_profile_save()
        stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["PLA"]["quote_material"], "0.16")
        self.app.calculate()
        self.assertIsNotNone(self.app.last_quote)

    def test_non_numeric_setting_is_rejected_without_overwriting_saved_value(self) -> None:
        self.app.profile_vars["cost_machine"].set("abc")
        self.assertEqual(self.app.profiles["PLA"]["cost_machine"], "1.00")
        self.assertIn("不是有效数字", self.app.profile_validation_notice.get())
        stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["PLA"]["cost_machine"], "1.00")


class EditingStateTests(HiddenAppTestCase):
    def test_expedited_flag_survives_save_load_and_edit(self) -> None:
        self.fill_quote(expedited=True)
        self.app.generate_order_no()
        self.app.add_to_statistics()
        saved = self.app.statistics_orders[0]
        self.assertTrue(saved["is_expedited"])
        loaded = self.app.statistics_database.load()
        self.assertEqual(len(loaded), 1)
        self.assertTrue(loaded[0]["is_expedited"])

        self.app.clear_order()
        self.start_editing(loaded[0])
        self.assertTrue(self.app.is_expedited.get())
        self.assertIsNone(self.app.last_quote)
        self.app.calculate()
        self.assertIsNotNone(self.app.last_quote)
        self.assertTrue(self.app.last_quote["is_expedited"])

    def test_editing_updates_original_and_clears_edit_state(self) -> None:
        self.fill_quote()
        original = self.add_current_quote().copy()
        original_no = original["order_no"]
        self.start_editing(self.app.statistics_orders[0])
        self.assertEqual(self.app.editing_order_no, original_no)
        self.assertEqual(self.app.add_to_statistics_button.cget("text"), "更新统计")
        self.assertEqual(str(self.app.cancel_statistics_edit_button.cget("state")), "normal")
        self.assertIsNone(self.app.last_quote)

        new_no = f"{original_no}-R"
        self.app.order_no.set(new_no)
        self.app.order_vars["hours"].set("12")
        self.app.calculate()
        self.app.add_to_statistics()

        self.assertEqual(len(self.app.statistics_orders), 1)
        updated = self.app.statistics_orders[0]
        self.assertEqual(updated["order_no"], new_no)
        self.assertEqual(updated["created_at"], original["created_at"])
        self.assertEqual(updated["order"]["hours"], 12.0)
        self.assertIsNone(self.app.editing_order_no)
        self.assertEqual(self.app.add_to_statistics_button.cget("text"), "加入统计")
        self.assertEqual(str(self.app.cancel_statistics_edit_button.cget("state")), "disabled")
        self.assertEqual([item["order_no"] for item in self.app.statistics_database.load()], [new_no])

    def test_cancel_or_clear_exits_edit_mode_without_touching_original(self) -> None:
        self.fill_quote()
        original = self.add_current_quote().copy()
        self.start_editing(self.app.statistics_orders[0])
        self.app.cancel_statistics_edit()
        self.assertIsNone(self.app.editing_order_no)
        self.assertEqual(self.app.add_to_statistics_button.cget("text"), "加入统计")
        self.assertEqual(str(self.app.cancel_statistics_edit_button.cget("state")), "disabled")

        self.app.order_no.set("NEW-ORDER")
        self.app.calculate()
        self.app.add_to_statistics()
        self.assertEqual(len(self.app.statistics_orders), 2)
        original_after = next(item for item in self.app.statistics_orders if item["order_no"] == original["order_no"])
        self.assertEqual(original_after["created_at"], original["created_at"])
        self.assertEqual(original_after["order"]["hours"], original["order"]["hours"])

        self.start_editing(self.app.statistics_orders[-1])
        self.assertIsNotNone(self.app.editing_order_no)
        self.app.clear_order()
        self.assertIsNone(self.app.editing_order_no)
        self.assertIsNone(self.app.last_quote)
        self.assertEqual(self.app.add_to_statistics_button.cget("text"), "加入统计")
        self.assertEqual(str(self.app.cancel_statistics_edit_button.cget("state")), "disabled")

    def test_deleting_or_clearing_orders_exits_edit_mode(self) -> None:
        self.fill_quote()
        first = self.add_current_quote()
        self.start_editing(first)
        self.app.statistics_tree.selection_set(self.tree_iid_for(first["order_no"]))
        self.app.ask_centered_confirm = lambda *args, **kwargs: True
        self.app.remove_selected_statistics()
        self.assertIsNone(self.app.editing_order_no)
        self.assertEqual(self.app.statistics_orders, [])

        self.fill_quote()
        second = self.add_current_quote()
        self.start_editing(second)
        self.app.ask_centered_text = lambda *args, **kwargs: "123456"
        self.app.ask_centered_confirm = lambda *args, **kwargs: True
        self.app.clear_statistics()
        self.assertIsNone(self.app.editing_order_no)
        self.assertEqual(self.app.statistics_orders, [])


class OrderNumberGenerationTests(HiddenAppTestCase):
    @staticmethod
    def next_number(order_no: str) -> str:
        prefix, serial = order_no.rsplit("-", 1)
        return f"{prefix}-{int(serial) + 1:03d}"

    def delete_order(self, order_no: str) -> None:
        self.app.statistics_tree.selection_set(self.tree_iid_for(order_no))
        self.app.ask_centered_confirm = lambda *args, **kwargs: True
        self.app.remove_selected_statistics()

    def test_deleted_last_order_number_is_not_reused(self) -> None:
        self.fill_quote()
        first = self.add_current_quote().copy()
        self.fill_quote()
        second = self.add_current_quote().copy()

        self.delete_order(second["order_no"])
        self.app.generate_order_no()

        self.assertEqual(self.app.order_no.get(), self.next_number(second["order_no"]))
        self.assertNotEqual(self.app.order_no.get(), first["order_no"])

    def test_deleted_middle_order_number_is_not_filled(self) -> None:
        orders = []
        for _ in range(3):
            self.fill_quote()
            orders.append(self.add_current_quote().copy())

        self.delete_order(orders[1]["order_no"])
        self.app.generate_order_no()

        self.assertEqual(self.app.order_no.get(), self.next_number(orders[2]["order_no"]))

    def test_clearing_statistics_does_not_reset_order_numbers(self) -> None:
        self.fill_quote()
        last = self.add_current_quote().copy()
        self.app.ask_centered_text = lambda *args, **kwargs: "123456"
        self.app.ask_centered_confirm = lambda *args, **kwargs: True

        self.app.clear_statistics()
        self.app.generate_order_no()

        self.assertEqual(self.app.statistics_orders, [])
        self.assertEqual(self.app.order_no.get(), self.next_number(last["order_no"]))


class PrintOptionsTests(HiddenAppTestCase):
    def test_defaults_and_available_options(self) -> None:
        self.assertEqual(self.app.order_infill.get(), "15")
        self.assertEqual(self.app.order_quality.get(), "0.20mm 高质量")
        self.assertEqual(float(self.app.order_infill_spinbox.cget("from")), 0.0)
        self.assertEqual(float(self.app.order_infill_spinbox.cget("to")), 100.0)
        self.assertEqual(
            tuple(self.app.order_quality_combo.cget("values")),
            (
                "0.08mm 高质量", "0.12mm 高质量", "0.16mm 高质量", "0.16mm 标准",
                "0.20mm 高质量", "0.20mm 标准", "0.24mm 标准",
            ),
        )
        self.assertEqual(str(self.app.order_quality_combo.cget("state")), "readonly")

    def test_selected_options_are_quoted_saved_and_shown_in_statistics(self) -> None:
        self.fill_quote()
        self.app.order_infill.set("35")
        self.app.order_quality.set("0.12mm 高质量")
        self.app.calculate()

        self.assertEqual(self.app.last_quote["infill_percent"], 35)
        self.assertEqual(self.app.last_quote["print_quality"], "high_012")
        self.assertEqual(self.app.result_vars["infill"].get(), "35%")
        self.assertEqual(self.app.result_vars["print_quality"].get(), "0.12mm 高质量")

        self.app.generate_order_no()
        self.app.add_to_statistics()
        saved = self.app.statistics_orders[-1]
        self.assertEqual(saved["infill_percent"], 35)
        self.assertEqual(saved["print_quality"], "high_012")
        loaded = self.app.statistics_database.load()
        self.assertEqual(loaded[0]["infill_percent"], 35)
        self.assertEqual(loaded[0]["print_quality"], "high_012")

        columns = tuple(self.app.statistics_tree.cget("columns"))
        values = self.app.statistics_tree.item(self.tree_iid_for(saved["order_no"]), "values")
        row = dict(zip(columns, values))
        self.assertEqual(row["infill"], "35%")
        self.assertEqual(row["quality"], "0.12mm 高质量")

    def test_changing_print_options_invalidates_quote(self) -> None:
        self.fill_quote()
        self.assertIsNotNone(self.app.last_quote)

        self.app.order_infill.set("45")

        self.assertIsNone(self.app.last_quote)
        self.assertEqual(self.app.result_vars["infill"].get(), "—")
        self.assertIn("重新计算", self.app.statistics_notice.get())

        self.app.calculate()
        self.assertEqual(self.app.last_quote["infill_percent"], 45)
        self.app.order_quality.set("0.24mm 标准")
        self.assertIsNone(self.app.last_quote)
        self.assertEqual(self.app.result_vars["print_quality"].get(), "—")
        self.assertIn("重新计算", self.app.statistics_notice.get())

    def test_invalid_infill_is_rejected_before_quoting(self) -> None:
        for invalid in ("", "-1", "101", "15.5", "abc"):
            with self.subTest(infill=invalid):
                self.app.order_infill.set("15")
                self.fill_quote()
                self.app.order_infill.set(invalid)

                self.app.calculate()

                self.assertIsNone(self.app.last_quote)
                self.assertEqual(self.alerts[-1][0], "填充率无效")

    def test_editing_restores_print_options_and_clear_resets_them(self) -> None:
        self.fill_quote()
        self.app.order_infill.set("35")
        self.app.order_quality.set("0.24mm 标准")
        self.app.calculate()
        saved = self.add_current_quote().copy()

        self.app.clear_order()
        self.assertEqual(self.app.order_infill.get(), "15")
        self.assertEqual(self.app.order_quality.get(), "0.20mm 高质量")

        self.start_editing(saved)
        self.assertEqual(self.app.order_infill.get(), "35")
        self.assertEqual(self.app.order_quality.get(), "0.24mm 标准")

    def test_legacy_order_without_print_options_is_shown_as_unrecorded(self) -> None:
        self.fill_quote()
        self.app.generate_order_no()
        self.app.add_to_statistics()
        saved = self.app.statistics_orders[-1]
        saved.pop("infill_percent")
        saved.pop("print_quality")
        self.app._refresh_statistics()

        columns = tuple(self.app.statistics_tree.cget("columns"))
        values = self.app.statistics_tree.item(self.tree_iid_for(saved["order_no"]), "values")
        row = dict(zip(columns, values))
        self.assertEqual(row["infill"], "未记录")
        self.assertEqual(row["quality"], "未记录")

        self.start_editing(saved)
        self.assertEqual(self.app.order_infill.get(), "15")
        self.assertEqual(self.app.order_quality.get(), "0.20mm 高质量")

    def test_legacy_quality_codes_are_mapped_to_new_options(self) -> None:
        self.fill_quote()
        self.app.generate_order_no()
        self.app.add_to_statistics()
        saved = self.app.statistics_orders[-1]
        columns = tuple(self.app.statistics_tree.cget("columns"))
        for legacy_code, expected in (
            ("ultra", "0.08mm 高质量"),
            ("extra_fine", "0.08mm 高质量"),
            ("fine", "0.12mm 高质量"),
            ("optimal", "0.16mm 高质量"),
            ("standard", "0.20mm 标准"),
            ("draft", "0.24mm 标准"),
            ("extra_draft", "0.24mm 标准"),
        ):
            with self.subTest(legacy_code=legacy_code):
                saved["print_quality"] = legacy_code
                self.app._refresh_statistics()
                values = self.app.statistics_tree.item(self.tree_iid_for(saved["order_no"]), "values")
                row = dict(zip(columns, values))
                self.assertEqual(row["quality"], expected)

                self.start_editing(saved)
                self.assertEqual(self.app.order_quality.get(), expected)


class FirstRunConfigTests(HiddenAppTestCase):
    def test_missing_local_config_is_created_from_template(self) -> None:
        self.assertTrue(self.config_path.exists())
        stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(set(stored), {"PLA", "PETG"})
        self.assertIsNone(getattr(self.app, "_profile_load_error", None))


class BundledTemplateFallbackTests(HiddenAppTestCase):
    def prepare_data(self) -> None:
        self.template_path.unlink()

    def test_missing_data_template_falls_back_to_bundled_copy(self) -> None:
        self.assertFalse(self.template_path.exists())
        self.assertTrue(self.config_path.exists())
        self.assertEqual(set(self.app.profiles), {"PLA", "PETG"})
        self.assertEqual(self.app.profiles["PLA"]["quote_material"], "0.15")


class ExistingValidConfigTests(HiddenAppTestCase):
    def prepare_data(self) -> None:
        profiles = {name: dict(values) for name, values in PROFILE_DEFAULTS.items()}
        self.original_config = json.dumps(profiles, ensure_ascii=False, indent=4) + "\n"
        self.config_path.write_text(self.original_config, encoding="utf-8")

    def test_valid_local_config_is_not_rewritten_on_startup(self) -> None:
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), self.original_config)
        self.assertIsNone(getattr(self.app, "_profile_load_error", None))


class BrokenConfigTests(HiddenAppTestCase):
    def prepare_data(self) -> None:
        self.original_config = '{ "PLA": { this is not valid JSON'
        self.config_path.write_text(self.original_config, encoding="utf-8")

    def test_broken_local_config_is_preserved_and_reported(self) -> None:
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), self.original_config)
        self.assertTrue(getattr(self.app, "_profile_load_error", None))
        self.assertEqual(set(self.app.profiles), {"PLA", "PETG"})
        self.assertEqual(self.app.profiles["PLA"]["quote_material"], "0.15")
        self.assertEqual([title for title, _ in self.alerts], ["耗材配置读取失败"])


class ProfileSaveFailureTests(HiddenAppTestCase):
    def test_save_failure_alerts_once_and_success_resets_alert_state(self) -> None:
        with patch.object(profile_repository, "save_json", side_effect=OSError("disk full")):
            self.app.profile_vars["quote_material"].set("0.18")
            self.app.profile_vars["quote_material"].set("0.19")
            self.app._flush_pending_profile_save()
        self.assertEqual(self.app.profiles["PLA"]["quote_material"], "0.19")
        self.assertEqual([title for title, _ in self.alerts], ["保存失败"])

        self.app.profile_vars["quote_material"].set("0.20")
        self.app._flush_pending_profile_save()
        stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["PLA"]["quote_material"], "0.20")
        self.assertFalse(self.app._profile_save_error_shown)

        with patch.object(profile_repository, "save_json", side_effect=OSError("disk full again")):
            self.app.profile_vars["quote_material"].set("0.21")
            self.app._flush_pending_profile_save()
        self.assertEqual([title for title, _ in self.alerts], ["保存失败", "保存失败"])


class ProfileSaveDebounceTests(HiddenAppTestCase):
    def test_rapid_edits_are_coalesced_into_one_disk_write(self) -> None:
        with patch.object(profile_repository, "save_json", wraps=profile_repository.save_json) as save:
            self.app.profile_vars["quote_material"].set("0.16")
            self.app.profile_vars["quote_material"].set("0.17")
            self.app.profile_vars["quote_material"].set("0.18")
            self.assertEqual(save.call_count, 0)
            stored = json.loads(self.config_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["PLA"]["quote_material"], "0.15")

            self.app._flush_pending_profile_save()
            self.assertEqual(save.call_count, 1)
            stored = json.loads(self.config_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["PLA"]["quote_material"], "0.18")


class StatisticsSummaryTests(HiddenAppTestCase):
    def test_latest_order_is_independent_of_current_sort(self) -> None:
        self.fill_quote(hours="10")
        first = self.add_current_quote().copy()
        self.fill_quote(hours="20")
        second = self.add_current_quote()
        first_item = next(item for item in self.app.statistics_orders if item["order_no"] == first["order_no"])
        second_item = next(item for item in self.app.statistics_orders if item["order_no"] == second["order_no"])
        first_item["created_at"] = "2026-01-01T00:00:00"
        second_item["created_at"] = "2026-02-01T00:00:00"

        # Sort by quote ascending: the older, cheaper order is the first row.
        self.app.statistics_sort_column = "quote"
        self.app.statistics_sort_reverse = False
        self.app._refresh_statistics()

        self.assertEqual(self.app.statistics_tree.item(self.app.statistics_tree.get_children()[0], "values")[0], first["order_no"])
        self.assertIn(f"最新订单：{second['order_no']}", self.app.statistics_summary.get())


class StatisticsPaginationTests(HiddenAppTestCase):
    def test_pagination_limits_visible_rows_and_resets_page_on_filter(self) -> None:
        with patch.object(statistics_service, "DEFAULT_PAGE_SIZE", 2):
            for _ in range(5):
                self.fill_quote()
                self.add_current_quote()
            self.assertEqual(len(self.app.statistics_orders), 5)
            self.assertEqual(len(self.app.statistics_tree.get_children()), 2)
            self.assertIn("第 1/3 页", self.app.statistics_page_label.get())
            self.assertEqual(str(self.app.statistics_prev_button.cget("state")), "disabled")
            self.assertEqual(str(self.app.statistics_next_button.cget("state")), "normal")

            self.app.change_statistics_page(1)
            self.assertIn("第 2/3 页", self.app.statistics_page_label.get())
            self.app.change_statistics_page(10)
            self.assertIn("第 3/3 页", self.app.statistics_page_label.get())
            self.assertEqual(len(self.app.statistics_tree.get_children()), 1)
            self.assertEqual(str(self.app.statistics_next_button.cget("state")), "disabled")
            self.app.change_statistics_page(-10)
            self.assertIn("第 1/3 页", self.app.statistics_page_label.get())

            self.app.change_statistics_page(1)
            target_no = self.app.statistics_orders[0]["order_no"]
            self.app.statistics_query.set(target_no)
            self.app.apply_statistics_filter()
            self.assertIn("第 1/1 页", self.app.statistics_page_label.get())
            self.assertEqual(len(self.app.statistics_tree.get_children()), 1)


class DatePickerDialogTests(HiddenAppTestCase):
    def test_month_navigation_and_day_choice_update_target_and_notify(self) -> None:
        target = self.app.statistics_start_date
        calls: list[bool] = []
        dialog = DatePickerDialog(self.app, target, date(2026, 3, 4), lambda: calls.append(True))

        dialog._change_month(-1)
        self.assertEqual(dialog.current, [2026, 2])
        dialog._choose(15)

        self.assertEqual(target.get(), "2026-02-15")
        self.assertEqual(calls, [True])


class CorruptOrderDatabaseTests(HiddenAppTestCase):
    def prepare_data(self) -> None:
        database_path = self.data_dir / "orders.db"
        with closing(sqlite3.connect(database_path)) as db:
            with db:
                db.execute("CREATE TABLE orders (order_no TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                db.execute(
                    "INSERT INTO orders(order_no, payload) VALUES (?, ?)",
                    ("BAD-001", "{not valid json"),
                )

    def test_startup_reports_corrupt_history_but_keeps_running(self) -> None:
        self.assertEqual(self.app.statistics_orders, [])
        self.assertEqual([title for title, _ in self.alerts], ["历史订单读取失败"])
        self.assertIn("BAD-001", self.alerts[0][1])


if __name__ == "__main__":
    unittest.main()
