"""3D 打印代打计价器：每种耗材拥有独立的完整报价配置。"""

from math import isfinite
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from .views.quote_view import QuoteViewMixin
from .views.details_view import DetailsViewMixin
from .views.settings_view import SettingsViewMixin
from .views.profile_dialogs import ProfileDialogsMixin
from .views.statistics_view import StatisticsViewMixin
from .. import __version__
from ..application.quote_service import QuoteService
from ..domain.print_options import (
    DEFAULT_INFILL_PERCENT,
    DEFAULT_PRINT_QUALITY,
    PRINT_QUALITY_LABELS,
)
from ..infrastructure.app_settings import load_app_settings
from ..infrastructure.profile_repository import ProfileRepository
from ..infrastructure.statistics_database import StatisticsDatabase

APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", APP_ROOT))
DATA_DIR = APP_ROOT / "data"

class PriceCalculatorApp(QuoteViewMixin, DetailsViewMixin, SettingsViewMixin, ProfileDialogsMixin, StatisticsViewMixin, tk.Tk):
    ORDER_DEFAULTS = {"hours": "", "weight": "", "plates": "1", "other_fee": "0"}

    def __init__(self) -> None:
        super().__init__()
        self.withdraw()
        self.title(f"3D 打印代打计价器 V{__version__}")
        self._set_window_icon()
        self.geometry("880x700")
        self.minsize(780, 620)
        self.quote_service = QuoteService()
        self.statistics_database = StatisticsDatabase(DATA_DIR / "orders.db")
        self.statistics_orders = self.statistics_database.load()
        self.app_settings = load_app_settings(DATA_DIR / "app_settings.json")
        template_path = DATA_DIR / "material_profiles.template.jsonc"
        if not template_path.exists():
            # A standalone exe carries the template inside its bundle.
            bundled_template = RESOURCE_ROOT / "data" / "material_profiles.template.jsonc"
            if bundled_template.exists():
                template_path = bundled_template
        self.profile_repository = ProfileRepository(
            DATA_DIR / "material_profiles.json", template_path
        )
        self.last_quote = None
        self.editing_order_no: str | None = None
        self.profiles = self._load_profiles()
        first_material = next(iter(self.profiles))
        self.order_vars = {key: tk.StringVar(value=value) for key, value in self.ORDER_DEFAULTS.items()}
        self.order_material = tk.StringVar(value=first_material)
        self.order_color = tk.StringVar()
        self.order_infill = tk.StringVar(value=str(DEFAULT_INFILL_PERCENT))
        self.order_quality = tk.StringVar(value=PRINT_QUALITY_LABELS[DEFAULT_PRINT_QUALITY])
        self.edit_material = tk.StringVar(value=first_material)
        self.is_expedited = tk.BooleanVar()
        self.additional_note = tk.StringVar()
        self.order_no = tk.StringVar()
        self.statistics_notice = tk.StringVar()
        self.profile_vars = {key: tk.StringVar() for key in self.profile_repository.default_profiles["PLA"]}
        self._loading_profile = False
        self._profile_save_job: str | None = None
        self.result_vars = {key: tk.StringVar(value="—") for key in (
            "order_type", "order_info", "actual_base", "quote_base", "expedite_fee", "other_fee",
            "batch_fee", "actual_total", "quote_subtotal", "pricing_base", "final_price", "profit", "steps",
            "quote_time", "material", "color", "infill", "print_quality", "hours", "weight", "plates", "note",
        )}
        self._configure_style()
        self._build_ui()
        for variable in self.profile_vars.values():
            variable.trace_add("write", self._save_profile)
        self.edit_material.trace_add("write", self._load_profile)
        for variable in (
            *self.order_vars.values(), self.order_material, self.order_color,
            self.order_infill, self.order_quality, self.is_expedited, self.additional_note,
        ):
            variable.trace_add("write", self._invalidate_quote)
        self._load_profile()
        initialization_error = None
        if getattr(self, "_profiles_need_initialization", False) and not self._persist_profiles():
            initialization_error = getattr(self, "_profile_save_error", None)
        self.bind("<Return>", lambda _event: self.calculate())
        self.protocol("WM_DELETE_WINDOW", self._close_app)
        self._center_on_screen()
        self.deiconify()
        self.entry_hours.focus_set()
        self._report_startup_problems(initialization_error)

    def _close_app(self) -> None:
        self._flush_pending_profile_save()
        self.destroy()

    def destroy(self) -> None:
        self._cancel_pending_profile_save()
        super().destroy()

    def _report_startup_problems(self, initialization_error: str | None) -> None:
        problems: list[tuple[str, str]] = []
        load_error = getattr(self, "_profile_load_error", None)
        if load_error:
            message = (
                f"无法读取本机耗材配置：{load_error}\n"
                "本次已临时使用模板配置，原文件未被覆盖。\n"
                "请检查 data/material_profiles.json 后重新启动。"
            )
            problems.append(("耗材配置读取失败", message))
        elif initialization_error:
            message = f"无法创建默认耗材配置：{initialization_error}"
            problems.append(("保存耗材配置失败", message))
        load_errors = getattr(self.statistics_database, "load_errors", [])
        if load_errors:
            preview = "\n".join(load_errors[:3])
            if len(load_errors) > 3:
                preview += f"\n……另有 {len(load_errors) - 3} 条"
            problems.append((
                "历史订单读取失败",
                f"有 {len(load_errors)} 条历史订单无法读取，已跳过这些记录，数据库内容未被删除。\n"
                f"{preview}\n请检查 data/orders.db。",
            ))
        if not problems:
            return
        if len(problems) == 1:
            title, message = problems[0]
        else:
            title = "启动提示"
            message = "\n\n".join(
                f"【{problem_title}】\n{problem_message}" for problem_title, problem_message in problems
            )
        self.after_idle(lambda: self.show_centered_alert(title, message))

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
            try:
                number = float(text)
            except ValueError as error:
                raise ValueError(f"“{text}”不是有效数字。") from error
            if not isfinite(number):
                raise ValueError("请输入有限的数字，不能使用 NaN 或无穷大。")
            numbers[key] = number
        return numbers

if __name__ == "__main__":
    PriceCalculatorApp().mainloop()
