import tkinter as tk
from tkinter import ttk
from datetime import date, datetime
from ...application import statistics_service
from ...domain.print_options import (
    DEFAULT_PRINT_QUALITY,
    PRINT_QUALITY_LABELS,
    format_infill,
    format_print_quality,
    infill_input_value,
    normalize_print_quality,
)
from .date_picker_dialog import DatePickerDialog


class StatisticsViewMixin:
    def _build_statistics_tab(self, parent: ttk.Frame) -> None:
        self.statistics_page = 1
        self._build_statistics_toolbar(parent)
        self._build_statistics_filters(parent)
        self._build_statistics_table(parent)
        self._build_statistics_actions(parent)
        self.statistics_tree.bind("<Double-1>", lambda _event: self.view_selected_statistics())
        self._refresh_statistics()

    def _build_statistics_toolbar(self, parent: ttk.Frame) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 10))
        self.statistics_summary = tk.StringVar(value="尚未加入统计订单")
        ttk.Label(toolbar, textvariable=self.statistics_summary, style="Hint.TLabel").pack(side="left")

    def _build_statistics_filters(self, parent: ttk.Frame) -> None:
        self.statistics_query = tk.StringVar()
        self.statistics_material_filter = tk.StringVar(value="全部耗材")
        self.statistics_date_range = tk.StringVar(value="全部时间")
        self.statistics_start_date = tk.StringVar()
        self.statistics_end_date = tk.StringVar()
        filters = ttk.LabelFrame(parent, text="筛选查询", padding=8)
        filters.pack(fill="x", pady=(0, 10))
        self._build_statistics_basic_filters(filters)
        self._build_statistics_date_filters(filters)

    def _build_statistics_basic_filters(self, parent: ttk.Frame) -> None:
        basic_filters = ttk.Frame(parent)
        basic_filters.pack(fill="x")
        ttk.Label(basic_filters, text="关键词").pack(side="left")
        query_entry = ttk.Entry(basic_filters, textvariable=self.statistics_query, width=20)
        query_entry.pack(side="left", padx=(6, 12))
        query_entry.bind("<Return>", lambda _event: self.apply_statistics_filter())
        ttk.Label(basic_filters, text="耗材").pack(side="left")
        self.statistics_material_combo = ttk.Combobox(
            basic_filters,
            textvariable=self.statistics_material_filter,
            values=("全部耗材", *tuple(self.profiles)),
            state="readonly",
            width=12,
        )
        self.statistics_material_combo.pack(side="left", padx=(6, 12))
        ttk.Button(basic_filters, text="查询", command=self.apply_statistics_filter).pack(side="left")
        ttk.Button(basic_filters, text="重置", command=self.reset_statistics_filter).pack(side="left", padx=(6, 0))
        ttk.Label(basic_filters, text="↓ 升序（小到大）  ↑ 降序（大到小）", style="Hint.TLabel").pack(side="right")

    def _build_statistics_date_filters(self, parent: ttk.Frame) -> None:
        date_filters = ttk.Frame(parent)
        date_filters.pack(fill="x", pady=(8, 0))
        ttk.Label(date_filters, text="时间范围").pack(side="left")
        date_range_combo = ttk.Combobox(
            date_filters,
            textvariable=self.statistics_date_range,
            values=("全部时间", "今天", "昨天", "本周", "本月", "上月", "近7天", "近30天", "自定义"),
            state="readonly",
            width=10,
        )
        date_range_combo.pack(side="left", padx=(6, 12))
        date_range_combo.bind("<<ComboboxSelected>>", self._on_statistics_date_range_changed)
        ttk.Label(date_filters, text="开始日期").pack(side="left")
        self.statistics_start_entry = ttk.Entry(date_filters, textvariable=self.statistics_start_date, width=12, state="disabled")
        self.statistics_start_entry.pack(side="left", padx=(6, 12))
        self.statistics_start_entry.bind("<Button-1>", lambda _event: self._open_date_picker(self.statistics_start_date))
        ttk.Label(date_filters, text="结束日期").pack(side="left")
        self.statistics_end_entry = ttk.Entry(date_filters, textvariable=self.statistics_end_date, width=12, state="disabled")
        self.statistics_end_entry.pack(side="left", padx=(6, 8))
        self.statistics_end_entry.bind("<Button-1>", lambda _event: self._open_date_picker(self.statistics_end_date))
        ttk.Label(date_filters, text="格式：YYYY-MM-DD", style="Hint.TLabel").pack(side="left")

    def _build_statistics_table(self, parent: ttk.Frame) -> None:
        columns = ("order_no", "created_at", "updated_at", "material", "color", "infill", "quality", "hours", "weight", "plates", "quote", "cost", "profit", "profit_rate", "note")
        table = ttk.Frame(parent)
        table.pack(fill="both", expand=True)
        self.statistics_tree = ttk.Treeview(table, columns=columns, show="headings", height=15)
        vertical_scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.statistics_tree.yview)
        horizontal_scrollbar = ttk.Scrollbar(table, orient="horizontal", command=self.statistics_tree.xview)
        self.statistics_tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        headings = {"order_no": "订单号", "created_at": "创建时间", "updated_at": "最近修改", "material": "耗材", "color": "颜色", "infill": "填充", "quality": "打印质量", "hours": "总加工时长", "weight": "消耗量", "plates": "盘数", "note": "备注", "quote": "报价", "cost": "实际成本", "profit": "预计利润", "profit_rate": "订单利润率"}
        self.statistics_headings = headings
        self.statistics_sort_column = "created_at"
        self.statistics_sort_reverse = True
        widths = {
            "order_no": 120,
            "material": 75,
            "color": 70,
            "infill": 80,
            "quality": 110,
            "hours": 95,
            "weight": 80,
            "plates": 55,
            "quote": 80,
            "cost": 90,
            "profit": 90,
            "profit_rate": 95,
            "created_at": 145,
            "updated_at": 145,
            "note": 150,
        }
        for key, title in headings.items():
            self.statistics_tree.heading(key, text=title, command=lambda column=key: self.sort_statistics(column))
            self.statistics_tree.column(key, width=widths[key], minwidth=50, anchor="center", stretch=False)
        self.statistics_tree.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)

    def _build_statistics_actions(self, parent: ttk.Frame) -> None:
        actions = ttk.Frame(parent)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="查看订单", command=self.view_selected_statistics).pack(side="left")
        ttk.Button(actions, text="编辑订单", command=self.edit_selected_statistics).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="删除选中订单", command=self.remove_selected_statistics).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="清空统计", command=self.clear_statistics).pack(side="right")
        page_controls = ttk.Frame(actions)
        page_controls.pack(side="right", padx=(0, 16))
        self.statistics_prev_button = ttk.Button(
            page_controls, text="上一页", width=6, command=lambda: self.change_statistics_page(-1)
        )
        self.statistics_prev_button.pack(side="left")
        self.statistics_page_label = tk.StringVar(value="第 1/1 页")
        ttk.Label(page_controls, textvariable=self.statistics_page_label).pack(side="left", padx=6)
        self.statistics_next_button = ttk.Button(
            page_controls, text="下一页", width=6, command=lambda: self.change_statistics_page(1)
        )
        self.statistics_next_button.pack(side="left")

    def add_to_statistics(self) -> None:
        if getattr(self, "last_quote", None) is None:
            self.show_centered_alert("请先计算报价", "请先填写订单信息并点击“计算报价”，再加入统计。")
            return
        order_no = self.order_no.get().strip()
        if not order_no:
            self.show_centered_alert("缺少订单号", "请先生成或填写订单号，再加入统计。")
            return
        editing_order_no = getattr(self, "editing_order_no", None)
        editing = None
        if editing_order_no is not None:
            editing = next((item for item in self.statistics_orders if item["order_no"] == editing_order_no), None)
            if editing is None:
                self._set_editing_order(None)
                self.show_centered_alert("原订单不存在", "要编辑的订单已不存在，已退出编辑模式，请重新加入统计。")
                return
        duplicate = next((item for item in self.statistics_orders if item["order_no"] == order_no and item is not editing), None)
        if duplicate:
            self.show_centered_alert("订单号已存在", f"订单号 {order_no} 已存在，请修改订单号。")
            return
        now = datetime.now().isoformat(timespec="seconds")
        item = self.last_quote.copy()
        item["order_no"] = order_no
        item["created_at"] = editing.get("created_at", now) if editing else now
        item["updated_at"] = now
        if editing:
            index = next(index for index, candidate in enumerate(self.statistics_orders) if candidate is editing)
            self.statistics_database.save(item, previous_order_no=editing["order_no"])
            self.statistics_orders[index] = item
            action = "更新"
        else:
            self.statistics_database.save(item)
            self.statistics_orders.append(item)
            action = "加入"
        self._set_editing_order(None)
        self.statistics_page = 1
        self._refresh_statistics()
        self.statistics_notice.set(f"已成功{action}统计：{order_no}")

    def _set_editing_order(self, order_no: str | None) -> None:
        self.editing_order_no = order_no
        add_button = getattr(self, "add_to_statistics_button", None)
        if add_button is not None:
            add_button.configure(text="更新统计" if order_no is not None else "加入统计")
        cancel_button = getattr(self, "cancel_statistics_edit_button", None)
        if cancel_button is not None:
            cancel_button.configure(state="normal" if order_no is not None else "disabled")

    def cancel_statistics_edit(self) -> None:
        if getattr(self, "editing_order_no", None) is None:
            return
        self._set_editing_order(None)
        self.statistics_notice.set("已取消编辑，可生成新订单号后作为新订单加入统计。")

    def generate_order_no(self) -> None:
        prefix = datetime.now().strftime("%Y%m%d")
        self.order_no.set(self.statistics_database.next_order_no(prefix))
        self.statistics_notice.set("")

    def reset_statistics_filter(self) -> None:
        self.statistics_query.set("")
        self.statistics_material_filter.set("全部耗材")
        self.statistics_date_range.set("全部时间")
        self.statistics_start_date.set("")
        self.statistics_end_date.set("")
        self.statistics_start_entry.configure(state="disabled")
        self.statistics_end_entry.configure(state="disabled")
        self.statistics_page = 1
        self._refresh_statistics()

    def apply_statistics_filter(self) -> None:
        if self.statistics_date_range.get() == "自定义":
            try:
                datetime.strptime(self.statistics_start_date.get().strip(), "%Y-%m-%d")
                datetime.strptime(self.statistics_end_date.get().strip(), "%Y-%m-%d")
            except ValueError:
                self.show_centered_alert("日期格式有误", "自定义日期请使用 YYYY-MM-DD 格式。")
                return
        self.statistics_page = 1
        self._refresh_statistics()

    def _on_statistics_date_range_changed(self, _event=None) -> None:
        custom = self.statistics_date_range.get() == "自定义"
        state = "readonly" if custom else "disabled"
        self.statistics_start_entry.configure(state=state)
        self.statistics_end_entry.configure(state=state)
        if not custom:
            self.statistics_start_date.set("")
            self.statistics_end_date.set("")
        self.statistics_page = 1
        self._refresh_statistics()

    def _open_date_picker(self, target: tk.StringVar) -> None:
        if self.statistics_date_range.get() != "自定义":
            return
        try:
            selected = datetime.strptime(target.get(), "%Y-%m-%d").date()
        except ValueError:
            selected = date.today()
        DatePickerDialog(self, target, selected, self._on_statistics_date_chosen)

    def _on_statistics_date_chosen(self) -> None:
        self.statistics_page = 1
        self._refresh_statistics()

    def _statistics_date_bounds(self) -> tuple[date | None, date | None]:
        return statistics_service.date_bounds(
            self.statistics_date_range.get(),
            self.statistics_start_date.get(),
            self.statistics_end_date.get(),
        )

    def sort_statistics(self, column: str) -> None:
        if self.statistics_sort_column == column:
            self.statistics_sort_reverse = not self.statistics_sort_reverse
        else:
            self.statistics_sort_column = column
            self.statistics_sort_reverse = False
        self.statistics_page = 1
        self._refresh_statistics()

    def change_statistics_page(self, delta: int) -> None:
        self.statistics_page = max(1, self.statistics_page + delta)
        self._refresh_statistics()

    def clear_statistics(self) -> None:
        if not self.statistics_orders:
            return
        verification_code = self.ask_centered_text("清空统计验证", "请输入清空统计验证码：", masked=True)
        if verification_code is None:
            return
        if verification_code != self.app_settings["clear_statistics_code"]:
            self.show_centered_alert("验证码错误", "验证码不正确，统计数据未清空。")
            return
        confirmed = self.ask_centered_confirm(
            "确认清空统计",
            f"确定清空全部 {len(self.statistics_orders)} 个统计订单吗？此操作无法撤销。",
        )
        if not confirmed:
            return
        self.statistics_orders.clear()
        self.statistics_database.clear()
        self._set_editing_order(None)
        self._refresh_statistics()

    def remove_selected_statistics(self) -> None:
        selected = self.statistics_tree.selection()
        if not selected:
            self.show_centered_alert("未选择订单", "请先在列表中选择要删除的订单。")
            return
        order_no = self.statistics_tree.item(selected[0], "values")[0]
        confirmed = self.ask_centered_confirm(
            "确认删除订单",
            f"确定删除订单 {order_no} 吗？此操作无法撤销。",
        )
        if not confirmed:
            return
        self.statistics_orders[:] = [item for item in self.statistics_orders if item["order_no"] != order_no]
        self.statistics_database.delete(order_no)
        if getattr(self, "editing_order_no", None) == order_no:
            self._set_editing_order(None)
        self._refresh_statistics()

    def _selected_statistics_item(self):
        selected = self.statistics_tree.selection()
        if not selected:
            self.show_centered_alert("未选择订单", "请先在列表中选择订单。")
            return None
        order_no = self.statistics_tree.item(selected[0], "values")[0]
        return next(item for item in self.statistics_orders if item["order_no"] == order_no)

    def view_selected_statistics(self) -> None:
        item = self._selected_statistics_item()
        if item is None:
            return
        order = item["order"]
        result = item["result"]
        profit_rate = result.profit / result.final_price if result.final_price else 0.0
        dialog = tk.Toplevel(self)
        dialog.title(f"订单详情 - {item['order_no']}")
        dialog.geometry("540x580")
        dialog.resizable(False, False)
        dialog.transient(self)

        content = ttk.Frame(dialog, padding=18)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="订单详情", style="Title.TLabel").pack(anchor="w")
        ttk.Label(content, text=item["order_no"], style="Hint.TLabel").pack(anchor="w", pady=(2, 12))

        basic = ttk.LabelFrame(content, text="订单信息", padding=12)
        basic.pack(fill="x")
        basic_rows = (
            ("耗材类型", item["material"]),
            ("打印颜色", item.get("color") or "未记录"),
            ("填充", format_infill(item.get("infill_percent"))),
            ("打印质量", format_print_quality(item.get("print_quality"))),
            ("总加工时长", f"{order['hours']:g} h"),
            ("消耗量", f"{order['weight']:g} g"),
            ("打印盘数", f"{order['plates']:g} 盘"),
            ("创建时间", item.get("created_at", "")),
            ("最近修改", item.get("updated_at", "")),
        )
        for row, (label, value) in enumerate(basic_rows):
            ttk.Label(basic, text=f"{label}：", style="ResultName.TLabel").grid(row=row, column=0, pady=3, sticky="w")
            ttk.Label(basic, text=value).grid(row=row, column=1, padx=(12, 0), pady=3, sticky="w")

        accounting = ttk.LabelFrame(content, text="核算信息", padding=12)
        accounting.pack(fill="x", pady=12)
        accounting_rows = (
            ("最终报价", f"{result.final_price:.2f} 元"),
            ("实际成本", f"{result.actual_total:.2f} 元"),
            ("预计利润", f"{result.profit:.2f} 元"),
            ("订单利润率", f"{profit_rate:.2%}"),
        )
        for row, (label, value) in enumerate(accounting_rows):
            ttk.Label(accounting, text=f"{label}：", style="ResultName.TLabel").grid(row=row, column=0, pady=3, sticky="w")
            ttk.Label(accounting, text=value).grid(row=row, column=1, padx=(12, 0), pady=3, sticky="w")

        note = ttk.LabelFrame(content, text="备注", padding=12)
        note.pack(fill="both", expand=True)
        ttk.Label(note, text=item.get("note") or "无", wraplength=460, justify="left").pack(anchor="w")
        ttk.Button(content, text="关闭", command=dialog.destroy).pack(anchor="e", pady=(12, 0))
        dialog.bind("<Return>", lambda _event: dialog.destroy())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.center_child_window(dialog)

    def edit_selected_statistics(self) -> None:
        item = self._selected_statistics_item()
        if item is None:
            return
        order = item["order"]
        self.order_material.set(item["material"])
        self.order_color.set(item.get("color", ""))
        self.order_infill.set(infill_input_value(item.get("infill_percent")))
        quality_code = normalize_print_quality(item.get("print_quality")) or DEFAULT_PRINT_QUALITY
        self.order_quality.set(PRINT_QUALITY_LABELS[quality_code])
        self.order_vars["hours"].set(str(order["hours"]))
        self.order_vars["weight"].set(str(order["weight"]))
        self.order_vars["plates"].set(str(order["plates"]))
        self.order_vars["other_fee"].set(str(order["other_fee"]))
        self.additional_note.set(item.get("note", ""))
        self.is_expedited.set(bool(item.get("is_expedited", item["result"].order_type.startswith("加急"))))
        self.order_no.set(item["order_no"])
        self._set_editing_order(item["order_no"])
        self.statistics_notice.set("")
        self._refresh_statistics()
        self.notebook.select(0)
        self.show_centered_alert(
            "订单已载入",
            f"订单 {item['order_no']} 已载入报价页面。修改并重新计算后点击“更新统计”；点击“取消编辑”可退出编辑。",
        )

    def _refresh_statistics(self) -> None:
        for item in self.statistics_tree.get_children():
            self.statistics_tree.delete(item)
        for column, title in self.statistics_headings.items():
            indicator = ""
            if column == self.statistics_sort_column:
                indicator = " ↑" if self.statistics_sort_reverse else " ↓"
            self.statistics_tree.heading(column, text=title + indicator)
        visible_orders = statistics_service.filter_orders(
            self.statistics_orders,
            self.statistics_query.get(),
            self.statistics_material_filter.get(),
            *self._statistics_date_bounds(),
        )
        visible_orders = statistics_service.sort_orders(
            visible_orders, self.statistics_sort_column, self.statistics_sort_reverse
        )
        summary = statistics_service.summarize(visible_orders)
        page_orders, self.statistics_page, page_count = statistics_service.paginate(
            visible_orders, self.statistics_page, statistics_service.DEFAULT_PAGE_SIZE
        )
        for item in page_orders:
            result = item["result"]
            order_profit_rate = statistics_service.profit_rate(result)
            self.statistics_tree.insert("", "end", values=(
                item["order_no"], item.get("created_at", ""), item.get("updated_at", ""),
                item["material"], item.get("color") or "未记录",
                format_infill(item.get("infill_percent")), format_print_quality(item.get("print_quality")),
                f"{item['order']['hours']:g}", f"{item['order']['weight']:g}",
                f"{item['order']['plates']:g}", f"{result.final_price:.2f}",
                f"{result.actual_total:.2f}", f"{result.profit:.2f}", f"{order_profit_rate:.2%}", item.get("note", "")))
        latest = statistics_service.latest_order_no(visible_orders)
        self.statistics_page_label.set(
            f"第 {self.statistics_page}/{page_count} 页（每页 {statistics_service.DEFAULT_PAGE_SIZE} 条）"
        )
        self.statistics_prev_button.configure(state="normal" if self.statistics_page > 1 else "disabled")
        self.statistics_next_button.configure(state="normal" if self.statistics_page < page_count else "disabled")
        self.statistics_summary.set(
            f"显示：{len(visible_orders)}/{len(self.statistics_orders)} 单    "
            f"总报价：{summary['total_quote']:.2f} 元    总成本：{summary['total_cost']:.2f} 元    "
            f"总利润：{summary['total_profit']:.2f} 元    综合利润率：{summary['overall_profit_rate']:.2%}    "
            f"平均利润率：{summary['average_profit_rate']:.2%}    最新订单：{latest}"
            if visible_orders else ("没有符合条件的订单" if self.statistics_orders else "尚未加入统计订单"))
