"""3D 打印代打计价器：每种耗材拥有独立的完整报价配置。"""

from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re
import sys
import tkinter as tk
from tkinter import ttk
from .views.quote_view import QuoteViewMixin
from .views.details_view import DetailsViewMixin
from .views.settings_view import SettingsViewMixin
from .views.profile_dialogs import ProfileDialogsMixin
from .views.statistics_view import StatisticsViewMixin
from ..infrastructure.statistics_database import StatisticsDatabase
from ..infrastructure.app_settings import load_app_settings

APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", APP_ROOT))
DATA_DIR = APP_ROOT / "data"
CONFIG_PATH = DATA_DIR / "material_profiles.json"
CONFIG_TEMPLATE_PATH = DATA_DIR / "material_profiles.template.jsonc"
PROFILE_DEFAULTS = {
    # 每种耗材都拥有一份完整配置；修改这里可调整程序首次启动时的默认值。
    "PLA": {
        # 机器参数：平均打印功率（kW）
        "power": "0.25",
        # 成本参数：真实支出，用于计算真实成本和利润
        "cost_material": "0.05", "cost_electricity": "0.60", "cost_machine": "1.00",
        # 计价参数：用于计算给客户的报价基础
        "quote_material": "0.15", "quote_electricity": "1.00", "quote_machine": "1.00", "profit_rate": "0.30",
        # 订单规则：最低计价基数、每盘服务费、加急费
        "minimum_base": "6", "batch_fee": "2", "expedite_fee": "5",
    },
    "PETG": {
        # PETG 可按较高温度、功率或折旧单独设置；字段含义与 PLA 相同。
        "power": "0.25", "cost_material": "0.05", "cost_electricity": "0.60", "cost_machine": "1.00",
        "quote_material": "0.15", "quote_electricity": "1.00", "quote_machine": "1.00", "profit_rate": "0.30",
        "minimum_base": "6", "batch_fee": "2", "expedite_fee": "5",
    },
}

@dataclass
class QuoteResult:
    order_type: str
    actual_base: float
    quote_base: float
    expedite_fee: float
    other_fee: float
    batch_fee: float
    actual_total: float
    quote_subtotal: float
    pricing_base: float
    final_price: float
    profit: float

class PriceCalculator:
    def calculate(self, order: dict[str, float], profile: dict[str, float], is_expedited: bool) -> QuoteResult:
        if order["hours"] < 0 or order["weight"] < 0 or order["other_fee"] < 0:
            raise ValueError("打印时长、耗材重量和其他附加费用不能为负数。")
        if order["plates"] < 1 or not order["plates"].is_integer():
            raise ValueError("打印盘数必须为大于等于 1 的整数。")
        if profile["profit_rate"] < 0:
            raise ValueError("利润率不能为负数。")

        actual_base = (
            (profile["power"] * profile["cost_electricity"] + profile["cost_machine"]) * order["hours"]
            + profile["cost_material"] * order["weight"]
        )
        quote_base = (
            (profile["power"] * profile["quote_electricity"] + profile["quote_machine"]) * order["hours"]
            + profile["quote_material"] * order["weight"]
        )

        expedite_fee = profile["expedite_fee"] if is_expedited else 0.0
        batch_fee = profile["batch_fee"] * order["plates"]
        total_fees = expedite_fee + order["other_fee"] + batch_fee
        actual_total = actual_base + total_fees
        quote_subtotal = quote_base + total_fees
        pricing_base = max(quote_subtotal, profile["minimum_base"])
        final_price = pricing_base * (1 + profile["profit_rate"])
        if quote_subtotal < profile["minimum_base"]:
            order_type = "加急最低计价订单" if is_expedited else "最低计价订单"
        else:
            order_type = "加急订单" if is_expedited else "常规订单"
        return QuoteResult(
            order_type, actual_base, quote_base, expedite_fee, order["other_fee"], batch_fee,
            actual_total, quote_subtotal, pricing_base, final_price, final_price - actual_total,
        )

class PriceCalculatorApp(QuoteViewMixin, DetailsViewMixin, SettingsViewMixin, ProfileDialogsMixin, StatisticsViewMixin, tk.Tk):
    ORDER_DEFAULTS = {"hours": "", "weight": "", "plates": "1", "other_fee": "0"}

    def __init__(self) -> None:
        super().__init__()
        self.withdraw()
        self.title("3D 打印代打计价器")
        self._set_window_icon()
        self.geometry("880x700")
        self.minsize(780, 620)
        self.calculator = PriceCalculator()
        self.statistics_database = StatisticsDatabase(DATA_DIR / "orders.db")
        self.statistics_orders = self.statistics_database.load()
        self.app_settings = load_app_settings(DATA_DIR / "app_settings.json")
        self.quote_added_to_statistics = False
        self.profiles = self._load_profiles()
        first_material = next(iter(self.profiles))
        self.order_vars = {key: tk.StringVar(value=value) for key, value in self.ORDER_DEFAULTS.items()}
        self.order_material = tk.StringVar(value=first_material)
        self.order_color = tk.StringVar()
        self.edit_material = tk.StringVar(value=first_material)
        self.is_expedited = tk.BooleanVar()
        self.additional_note = tk.StringVar()
        self.order_no = tk.StringVar()
        self.statistics_notice = tk.StringVar()
        self.profile_vars = {key: tk.StringVar() for key in PROFILE_DEFAULTS["PLA"]}
        self._loading_profile = False
        self.result_vars = {key: tk.StringVar(value="—") for key in (
            "order_type", "order_info", "actual_base", "quote_base", "expedite_fee", "other_fee",
            "batch_fee", "actual_total", "quote_subtotal", "pricing_base", "final_price", "profit", "steps",
            "quote_time", "material", "color", "hours", "weight", "plates", "note",
        )}
        self._configure_style()
        self._build_ui()
        for variable in self.profile_vars.values():
            variable.trace_add("write", self._save_profile)
        self.edit_material.trace_add("write", self._load_profile)
        self._load_profile()
        self._persist_profiles()
        self.bind("<Return>", lambda _event: self.calculate())
        self._center_on_screen()
        self.deiconify()
        self.entry_hours.focus_set()

    def _set_window_icon(self) -> None:
        png_path = RESOURCE_ROOT / "assets" / "app_icon_final.png"
        ico_path = RESOURCE_ROOT / "assets" / "app_icon.ico"
        try:
            if ico_path.exists():
                self.iconbitmap(default=str(ico_path))
            if png_path.exists():
                self._window_icon = tk.PhotoImage(file=png_path)
                self.iconphoto(True, self._window_icon)
        except tk.TclError:
            pass

    def _center_on_screen(self) -> None:
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def center_child_window(self, child: tk.Toplevel) -> None:
        self.update_idletasks()
        child.update_idletasks()
        width = child.winfo_width() or child.winfo_reqwidth()
        height = child.winfo_height() or child.winfo_reqheight()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - width) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - height) // 2)
        child.geometry(f"+{x}+{y}")

    def show_centered_alert(self, title: str, message: str) -> None:
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.resizable(False, False)
        dialog.transient(self)
        content = ttk.Frame(dialog, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=message, justify="left", wraplength=360).pack(anchor="w")
        ttk.Button(content, text="确定", command=dialog.destroy).pack(anchor="e", pady=(16, 0))
        dialog.bind("<Return>", lambda _event: dialog.destroy())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.center_child_window(dialog)
        dialog.grab_set()
        dialog.focus_force()

    def ask_centered_confirm(self, title: str, message: str) -> bool:
        result = {"confirmed": False}
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.resizable(False, False)
        dialog.transient(self)
        content = ttk.Frame(dialog, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=message, justify="left", wraplength=380).pack(anchor="w")
        actions = ttk.Frame(content)
        actions.pack(fill="x", pady=(16, 0))
        ttk.Button(actions, text="取消", command=dialog.destroy).pack(side="right")

        def confirm() -> None:
            result["confirmed"] = True
            dialog.destroy()

        ttk.Button(actions, text="确定", command=confirm).pack(side="right", padx=(0, 8))
        dialog.bind("<Return>", lambda _event: confirm())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.center_child_window(dialog)
        dialog.grab_set()
        dialog.focus_force()
        self.wait_window(dialog)
        return result["confirmed"]

    def ask_centered_text(self, title: str, message: str, masked: bool = False) -> str | None:
        result = {"value": None}
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.resizable(False, False)
        dialog.transient(self)
        content = ttk.Frame(dialog, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=message, justify="left", wraplength=380).pack(anchor="w")
        value = tk.StringVar()
        entry = ttk.Entry(content, textvariable=value, width=34, show="*" if masked else "")
        entry.pack(fill="x", pady=(10, 0))
        actions = ttk.Frame(content)
        actions.pack(fill="x", pady=(16, 0))
        ttk.Button(actions, text="取消", command=dialog.destroy).pack(side="right")

        def submit() -> None:
            result["value"] = value.get()
            dialog.destroy()

        ttk.Button(actions, text="确定", command=submit).pack(side="right", padx=(0, 8))
        entry.bind("<Return>", lambda _event: submit())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.center_child_window(dialog)
        dialog.grab_set()
        entry.focus_set()
        self.wait_window(dialog)
        return result["value"]

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 16, "bold"))
        style.configure("Hint.TLabel", foreground="#64748b")
        style.configure("Price.TLabel", font=("Microsoft YaHei UI", 24, "bold"), foreground="#c2410c")
        style.configure("ResultName.TLabel", foreground="#475569")
        style.configure("Card.TLabelframe", padding=12)
        style.configure("Card.TLabelframe.Label", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Action.TButton", font=("Microsoft YaHei UI", 10, "bold"), padding=(14, 8))

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="3D 打印报价", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="订单选择耗材后，将自动使用该耗材对应的完整参数配置。", style="Hint.TLabel").pack(anchor="w", pady=(2, 12))
        notebook = ttk.Notebook(outer)
        self.notebook = notebook
        notebook.pack(fill="both", expand=True)
        quote_tab = ttk.Frame(notebook, padding=12)
        settings_tab = ttk.Frame(notebook, padding=12)
        details_tab = ttk.Frame(notebook, padding=12)
        statistics_tab = ttk.Frame(notebook, padding=12)
        notebook.add(quote_tab, text="订单报价")
        notebook.add(settings_tab, text="参数设置")
        notebook.add(details_tab, text="内部核算明细")
        notebook.add(statistics_tab, text="统计核算")
        self._build_quote_tab(quote_tab)
        self._build_settings_tab(settings_tab)
        self._build_details_tab(details_tab)
        self._build_statistics_tab(statistics_tab)

    @staticmethod
    def _numbers(values: dict[str, str], empty_message: str) -> dict[str, float]:
        numbers = {}
        for key, text in values.items():
            text = text.strip()
            if not text:
                raise ValueError(empty_message)
            number = float(text)
            if not isfinite(number):
                raise ValueError("请输入有限的数字，不能使用 NaN 或无穷大。")
            numbers[key] = number
        return numbers

if __name__ == "__main__":
    PriceCalculatorApp().mainloop()

