import tkinter as tk
from tkinter import ttk
from datetime import date, datetime, timedelta
import calendar


class StatisticsViewMixin:
    def _build_statistics_tab(self, parent: ttk.Frame) -> None:
        toolbar = ttk.Frame(parent)
        toolbar.pack(fill="x", pady=(0, 10))
        self.statistics_summary = tk.StringVar(value="尚未加入统计订单")
        ttk.Label(toolbar, textvariable=self.statistics_summary, style="Hint.TLabel").pack(side="left")

        filters = ttk.LabelFrame(parent, text="筛选查询", padding=8)
        filters.pack(fill="x", pady=(0, 10))
        self.statistics_query = tk.StringVar()
        self.statistics_material_filter = tk.StringVar(value="全部耗材")
        self.statistics_date_range = tk.StringVar(value="全部时间")
        self.statistics_start_date = tk.StringVar()
        self.statistics_end_date = tk.StringVar()

        basic_filters = ttk.Frame(filters)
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

        date_filters = ttk.Frame(filters)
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

        columns = ("order_no", "created_at", "updated_at", "material", "color", "hours", "weight", "plates", "quote", "cost", "profit", "profit_rate", "note")
        table = ttk.Frame(parent)
        table.pack(fill="both", expand=True)
        self.statistics_tree = ttk.Treeview(table, columns=columns, show="headings", height=15)
        vertical_scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.statistics_tree.yview)
        horizontal_scrollbar = ttk.Scrollbar(table, orient="horizontal", command=self.statistics_tree.xview)
        self.statistics_tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        headings = {"order_no": "订单号", "created_at": "创建时间", "updated_at": "最近修改", "material": "耗材", "color": "颜色", "hours": "总加工时长", "weight": "消耗量", "plates": "盘数", "note": "备注", "quote": "报价", "cost": "实际成本", "profit": "预计利润", "profit_rate": "订单利润率"}
        self.statistics_headings = headings
        self.statistics_sort_column = "created_at"
        self.statistics_sort_reverse = True
        widths = {
            "order_no": 120,
            "material": 75,
            "color": 70,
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

        actions = ttk.Frame(parent)
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="查看订单", command=self.view_selected_statistics).pack(side="left")
        ttk.Button(actions, text="编辑订单", command=self.edit_selected_statistics).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="删除选中订单", command=self.remove_selected_statistics).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="清空统计", command=self.clear_statistics).pack(side="right")
        self.statistics_tree.bind("<Double-1>", lambda _event: self.view_selected_statistics())
        self._refresh_statistics()

    def add_to_statistics(self) -> None:
        if not hasattr(self, "last_quote"):
            return
        order_no = self.order_no.get().strip()
        if not order_no:
            self.show_centered_alert("缺少订单号", "请先生成或填写订单号，再加入统计。")
            return
        editing = getattr(self, "editing_statistics_item", None)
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
            index = self.statistics_orders.index(editing)
            self.statistics_orders[index] = item
            self.statistics_database.delete(editing["order_no"])
        else:
            self.statistics_orders.append(item)
        self.statistics_database.save(item)
        self.quote_added_to_statistics = True
        self.editing_statistics_item = None
        self._refresh_statistics()
        self.statistics_notice.set(f"已成功加入统计：{order_no}")

    def generate_order_no(self) -> None:
        prefix = datetime.now().strftime("%Y%m%d")
        serial = 1
        existing = {item["order_no"] for item in self.statistics_orders}
        while f"{prefix}-{serial:03d}" in existing:
            serial += 1
        self.order_no.set(f"{prefix}-{serial:03d}")
        self.statistics_notice.set("")

    def reset_statistics_filter(self) -> None:
        self.statistics_query.set("")
        self.statistics_material_filter.set("全部耗材")
        self.statistics_date_range.set("全部时间")
        self.statistics_start_date.set("")
        self.statistics_end_date.set("")
        self.statistics_start_entry.configure(state="disabled")
        self.statistics_end_entry.configure(state="disabled")
        self._refresh_statistics()

    def apply_statistics_filter(self) -> None:
        if self.statistics_date_range.get() == "自定义":
            try:
                datetime.strptime(self.statistics_start_date.get().strip(), "%Y-%m-%d")
                datetime.strptime(self.statistics_end_date.get().strip(), "%Y-%m-%d")
            except ValueError:
                self.show_centered_alert("日期格式有误", "自定义日期请使用 YYYY-MM-DD 格式。")
                return
        self._refresh_statistics()

    def _on_statistics_date_range_changed(self, _event=None) -> None:
        custom = self.statistics_date_range.get() == "自定义"
        state = "readonly" if custom else "disabled"
        self.statistics_start_entry.configure(state=state)
        self.statistics_end_entry.configure(state=state)
        if not custom:
            self.statistics_start_date.set("")
            self.statistics_end_date.set("")
        self._refresh_statistics()

    def _open_date_picker(self, target: tk.StringVar) -> None:
        if self.statistics_date_range.get() != "自定义":
            return
        try:
            selected = datetime.strptime(target.get(), "%Y-%m-%d").date()
        except ValueError:
            selected = date.today()

        dialog = tk.Toplevel(self)
        dialog.title("选择日期")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        current = [selected.year, selected.month]
        today_value = date.today()
        year_value = tk.StringVar(value=str(selected.year))
        month_value = tk.StringVar(value=str(selected.month))

        header = ttk.Frame(dialog, padding=(10, 10, 10, 4))
        header.pack(fill="x")
        ttk.Button(header, text="‹", width=3, command=lambda: change_month(-1)).pack(side="left")
        year_combo = ttk.Combobox(header, textvariable=year_value, values=tuple(range(2000, 2101)), state="readonly", width=6)
        year_combo.pack(side="left", padx=(8, 4))
        ttk.Label(header, text="年").pack(side="left")
        month_combo = ttk.Combobox(header, textvariable=month_value, values=tuple(range(1, 13)), state="readonly", width=4)
        month_combo.pack(side="left", padx=(8, 4))
        ttk.Label(header, text="月").pack(side="left", padx=(0, 8))
        ttk.Button(header, text="›", width=3, command=lambda: change_month(1)).pack(side="right")

        calendar_frame = ttk.Frame(dialog, padding=(10, 4, 10, 10))
        calendar_frame.pack()

        def choose(day: int) -> None:
            target.set(date(current[0], current[1], day).isoformat())
            dialog.destroy()
            self._refresh_statistics()

        def render() -> None:
            for widget in calendar_frame.winfo_children():
                widget.destroy()
            year_value.set(str(current[0]))
            month_value.set(str(current[1]))
            for column, title in enumerate(("一", "二", "三", "四", "五", "六", "日")):
                ttk.Label(calendar_frame, text=title, width=4, anchor="center").grid(row=0, column=column, pady=(0, 4))
            for row, week in enumerate(calendar.monthcalendar(current[0], current[1]), 1):
                for column, day in enumerate(week):
                    if day:
                        is_today = current[0] == today_value.year and current[1] == today_value.month and day == today_value.day
                        button_text = f"[{day}]" if is_today else str(day)
                        ttk.Button(calendar_frame, text=button_text, width=3, command=lambda value=day: choose(value)).grid(row=row, column=column, padx=1, pady=1)

        def change_month(offset: int) -> None:
            month = current[1] + offset
            current[0] += (month - 1) // 12
            current[1] = (month - 1) % 12 + 1
            render()

        def select_year_month(_event=None) -> None:
            current[0] = int(year_value.get())
            current[1] = int(month_value.get())
            render()

        year_combo.bind("<<ComboboxSelected>>", select_year_month)
        month_combo.bind("<<ComboboxSelected>>", select_year_month)

        footer = ttk.Frame(dialog, padding=(10, 0, 10, 10))
        footer.pack(fill="x")
        ttk.Label(footer, text=f"今天：{today_value.isoformat()}", style="Hint.TLabel").pack(side="left")
        ttk.Button(
            footer,
            text="选择今天",
            command=lambda: (target.set(today_value.isoformat()), dialog.destroy(), self._refresh_statistics()),
        ).pack(side="right")

        render()
        self.center_child_window(dialog)

    def _statistics_date_bounds(self) -> tuple[date | None, date | None]:
        selection = self.statistics_date_range.get()
        today = date.today()
        if selection == "今天":
            return today, today
        if selection == "昨天":
            yesterday = today - timedelta(days=1)
            return yesterday, yesterday
        if selection == "本周":
            return today - timedelta(days=today.weekday()), today
        if selection == "本月":
            return today.replace(day=1), today
        if selection == "上月":
            current_month = today.replace(day=1)
            last_month_end = current_month - timedelta(days=1)
            return last_month_end.replace(day=1), last_month_end
        if selection == "近7天":
            return today - timedelta(days=6), today
        if selection == "近30天":
            return today - timedelta(days=29), today
        if selection == "自定义":
            try:
                start = datetime.strptime(self.statistics_start_date.get().strip(), "%Y-%m-%d").date()
                end = datetime.strptime(self.statistics_end_date.get().strip(), "%Y-%m-%d").date()
            except ValueError:
                return None, None
            return (start, end) if start <= end else (end, start)
        return None, None

    def sort_statistics(self, column: str) -> None:
        if self.statistics_sort_column == column:
            self.statistics_sort_reverse = not self.statistics_sort_reverse
        else:
            self.statistics_sort_column = column
            self.statistics_sort_reverse = False
        self._refresh_statistics()

    def _filtered_statistics_orders(self) -> list[dict]:
        query = self.statistics_query.get().strip().lower()
        material = self.statistics_material_filter.get()
        start_date, end_date = self._statistics_date_bounds()
        items = []
        for item in self.statistics_orders:
            searchable = " ".join((item["order_no"], item["material"], item.get("color", ""), item.get("note", ""))).lower()
            if query and query not in searchable:
                continue
            if material != "全部耗材" and item["material"] != material:
                continue
            if start_date and end_date:
                try:
                    created_date = datetime.fromisoformat(item.get("created_at", "")).date()
                except ValueError:
                    continue
                if not start_date <= created_date <= end_date:
                    continue
            items.append(item)
        return sorted(items, key=self._statistics_sort_value, reverse=self.statistics_sort_reverse)

    def _statistics_sort_value(self, item: dict):
        result = item["result"]
        order = item["order"]
        values = {
            "order_no": item["order_no"],
            "created_at": item.get("created_at", ""),
            "updated_at": item.get("updated_at", ""),
            "material": item["material"],
            "color": item.get("color", ""),
            "hours": order["hours"],
            "weight": order["weight"],
            "plates": order["plates"],
            "quote": result.final_price,
            "cost": result.actual_total,
            "profit": result.profit,
            "profit_rate": result.profit / result.final_price if result.final_price else 0.0,
            "note": item.get("note", ""),
        }
        return values[self.statistics_sort_column]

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
        dialog.geometry("540x520")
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
        self.order_vars["hours"].set(str(order["hours"]))
        self.order_vars["weight"].set(str(order["weight"]))
        self.order_vars["plates"].set(str(order["plates"]))
        self.order_vars["other_fee"].set(str(order["other_fee"]))
        self.additional_note.set(item.get("note", ""))
        self.editing_statistics_item = item
        self.order_no.set(item["order_no"])
        self.statistics_notice.set("")
        self._refresh_statistics()
        self.notebook.select(0)
        self.show_centered_alert("订单已载入", f"订单 {item['order_no']} 已载入报价页面。修改后请重新计算并加入统计。")

    def _refresh_statistics(self) -> None:
        for item in self.statistics_tree.get_children():
            self.statistics_tree.delete(item)
        for column, title in self.statistics_headings.items():
            indicator = ""
            if column == self.statistics_sort_column:
                indicator = " ↑" if self.statistics_sort_reverse else " ↓"
            self.statistics_tree.heading(column, text=title + indicator)
        total_quote = total_cost = total_profit = 0.0
        order_profit_rates = []
        visible_orders = self._filtered_statistics_orders()
        for item in visible_orders:
            result = item["result"]
            order_profit_rate = result.profit / result.final_price if result.final_price else 0.0
            order_profit_rates.append(order_profit_rate)
            self.statistics_tree.insert("", "end", values=(
                item["order_no"], item.get("created_at", ""), item.get("updated_at", ""),
                item["material"], item.get("color") or "未记录", f"{item['order']['hours']:g}", f"{item['order']['weight']:g}",
                f"{item['order']['plates']:g}", f"{result.final_price:.2f}",
                f"{result.actual_total:.2f}", f"{result.profit:.2f}", f"{order_profit_rate:.2%}", item.get("note", "")))
            total_quote += result.final_price
            total_cost += result.actual_total
            total_profit += result.profit
        latest = visible_orders[0]["order_no"] if visible_orders else ""
        overall_profit_rate = total_profit / total_quote if total_quote else 0.0
        average_profit_rate = sum(order_profit_rates) / len(order_profit_rates) if order_profit_rates else 0.0
        self.statistics_summary.set(
            f"显示：{len(visible_orders)}/{len(self.statistics_orders)} 单    总报价：{total_quote:.2f} 元    "
            f"总成本：{total_cost:.2f} 元    总利润：{total_profit:.2f} 元    "
            f"综合利润率：{overall_profit_rate:.2%}    平均利润率：{average_profit_rate:.2%}    最新订单：{latest}"
            if visible_orders else ("没有符合条件的订单" if self.statistics_orders else "尚未加入统计订单"))
