import tkinter as tk
from tkinter import ttk
from datetime import datetime
from ...domain.print_options import (
    DEFAULT_INFILL_PERCENT,
    DEFAULT_PRINT_QUALITY,
    INFILL_MAX_PERCENT,
    INFILL_MIN_PERCENT,
    PRINT_QUALITY_BY_LABEL,
    PRINT_QUALITY_LABELS,
    format_infill,
    parse_infill_percent,
)


class QuoteViewMixin:
    @staticmethod
    def _entry(parent: ttk.Widget, variable: tk.StringVar, row: int, column: int, width: int = 12) -> ttk.Entry:
        entry = ttk.Entry(parent, textvariable=variable, width=width)
        entry.grid(row=row, column=column, padx=(0, 14), pady=5, sticky="w")
        return entry

    def _build_quote_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=2, minsize=285)
        parent.columnconfigure(1, weight=3, minsize=430)
        parent.rowconfigure(0, weight=1)

        order = ttk.LabelFrame(parent, text="订单信息", style="Card.TLabelframe")
        order.grid(row=0, column=1, padx=(10, 0), sticky="nsew")
        order.columnconfigure(0, weight=1)
        order.columnconfigure(1, weight=1)

        fields = (
            ("总加工时长（h）", "hours", 0, 0),
            ("消耗量（g）", "weight", 0, 1),
            ("打印盘数", "plates", 2, 0),
        )
        for label, key, row, column in fields:
            ttk.Label(order, text=label).grid(row=row, column=column, padx=(0, 12), pady=(6, 2), sticky="w")
            entry = ttk.Entry(order, textvariable=self.order_vars[key], width=16)
            entry.grid(row=row + 1, column=column, padx=(0, 12), pady=(0, 8), sticky="ew")
            if key == "hours":
                self.entry_hours = entry

        ttk.Label(order, text="耗材类型").grid(row=2, column=1, padx=(0, 12), pady=(6, 2), sticky="w")
        self.order_material_combo = ttk.Combobox(order, textvariable=self.order_material, values=tuple(self.profiles), state="readonly")
        self.order_material_combo.grid(row=3, column=1, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Checkbutton(order, text="加急订单", variable=self.is_expedited).grid(row=4, column=0, pady=(8, 2), sticky="w")
        ttk.Label(order, text="其他附加费用（元）").grid(row=5, column=0, padx=(0, 12), pady=(6, 2), sticky="w")
        ttk.Entry(order, textvariable=self.order_vars["other_fee"], width=16).grid(row=6, column=0, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Label(order, text="打印颜色").grid(row=5, column=1, padx=(0, 12), pady=(6, 2), sticky="w")
        self.order_color_combo = ttk.Combobox(
            order,
            textvariable=self.order_color,
            values=("黑色", "白色", "灰色", "红色", "橙色", "黄色", "绿色", "蓝色", "紫色", "粉色", "透明"),
        )
        self.order_color_combo.grid(row=6, column=1, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Label(order, text="填充率（%）").grid(row=7, column=0, padx=(0, 12), pady=(6, 2), sticky="w")
        self.order_infill_spinbox = ttk.Spinbox(
            order,
            from_=INFILL_MIN_PERCENT,
            to=INFILL_MAX_PERCENT,
            increment=5,
            textvariable=self.order_infill,
            width=10,
        )
        self.order_infill_spinbox.grid(row=8, column=0, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Label(order, text="打印质量").grid(row=7, column=1, padx=(0, 12), pady=(6, 2), sticky="w")
        self.order_quality_combo = ttk.Combobox(
            order,
            textvariable=self.order_quality,
            values=tuple(PRINT_QUALITY_LABELS.values()),
            state="readonly",
        )
        self.order_quality_combo.grid(row=8, column=1, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Label(order, text="附加备注").grid(row=9, column=0, columnspan=2, padx=(0, 12), pady=(6, 2), sticky="w")
        ttk.Entry(order, textvariable=self.additional_note).grid(row=10, column=0, columnspan=2, padx=(0, 12), pady=(0, 8), sticky="ew")
        ttk.Button(order, text="清空订单", command=self.clear_order).grid(row=11, column=0, pady=(14, 0), sticky="w")
        ttk.Button(order, text="计算报价", command=self.calculate, style="Action.TButton").grid(row=11, column=1, padx=(0, 12), pady=(14, 0), sticky="e")

        customer = ttk.LabelFrame(parent, text="客户报价预览", style="Card.TLabelframe")
        customer.grid(row=0, column=0, padx=(0, 10), sticky="nsew")
        customer.columnconfigure(1, weight=1)
        ttk.Label(customer, text="订单报价单", font=("Microsoft YaHei UI", 13, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Separator(customer).grid(row=1, column=0, columnspan=2, pady=(8, 10), sticky="ew")
        preview_rows = (
            ("订单号", self.order_no),
            ("订单类型", self.result_vars["order_type"]),
            ("报价时间", self.result_vars["quote_time"]),
            ("耗材类型", self.result_vars["material"]),
            ("打印颜色", self.result_vars["color"]),
            ("填充", self.result_vars["infill"]),
            ("打印质量", self.result_vars["print_quality"]),
            ("总加工时长", self.result_vars["hours"]),
            ("打印盘数", self.result_vars["plates"]),
            ("附加备注", self.result_vars["note"]),
        )
        for row, (label, variable) in enumerate(preview_rows, 2):
            ttk.Label(customer, text=f"{label}：", style="ResultName.TLabel").grid(row=row, column=0, pady=3, sticky="nw")
            ttk.Label(customer, textvariable=variable, wraplength=205, justify="left").grid(row=row, column=1, padx=(8, 0), pady=3, sticky="nw")
        ttk.Separator(customer).grid(row=12, column=0, columnspan=2, pady=(12, 10), sticky="ew")
        ttk.Label(customer, text="应付总价", style="ResultName.TLabel").grid(row=13, column=0, sticky="w")
        ttk.Label(customer, textvariable=self.result_vars["final_price"], style="Price.TLabel").grid(row=13, column=1, sticky="e")

        order_bar = ttk.Frame(parent, padding=(0, 12, 0, 0))
        order_bar.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Label(order_bar, text="订单号").pack(side="left")
        ttk.Entry(order_bar, textvariable=self.order_no, width=18).pack(side="left", padx=(6, 8))
        ttk.Button(order_bar, text="生成订单号", command=self.generate_order_no, style="Action.TButton").pack(side="left")
        self.add_to_statistics_button = ttk.Button(order_bar, text="加入统计", command=self.add_to_statistics, style="Action.TButton")
        self.add_to_statistics_button.pack(side="right")
        self.cancel_statistics_edit_button = ttk.Button(
            order_bar, text="取消编辑", command=self.cancel_statistics_edit, state="disabled"
        )
        self.cancel_statistics_edit_button.pack(side="right", padx=(0, 8))
        ttk.Label(order_bar, textvariable=self.statistics_notice, foreground="#15803d").pack(side="right", padx=(0, 12))

    def calculate(self) -> None:
        if getattr(self, "_profile_input_error", None):
            self.show_centered_alert(
                "耗材参数无效",
                f"{self._profile_input_error}\n请先在“参数设置”中修正后再计算。",
            )
            return
        self.statistics_notice.set("")
        color = self.order_color.get().strip()
        if not color:
            self.show_centered_alert("缺少打印颜色", "请选择或填写打印颜色。")
            return
        try:
            infill_percent = parse_infill_percent(self.order_infill.get())
        except ValueError as error:
            self.show_centered_alert("填充率无效", str(error))
            return
        infill_label = format_infill(infill_percent)
        quality_label = self.order_quality.get()
        print_quality = PRINT_QUALITY_BY_LABEL.get(quality_label)
        if print_quality is None:
            self.show_centered_alert("缺少打印质量", "请选择打印质量。")
            return
        try:
            order = self._numbers({key: var.get() for key, var in self.order_vars.items()}, "请填写完整的订单信息。")
            profile = self._numbers(self.profiles[self.order_material.get()], "请填写完整的耗材参数。")
            result = self.quote_service.quote(order, profile, self.is_expedited.get())
        except ValueError as error:
            self.last_quote = None
            self.show_centered_alert("输入有误", str(error))
            return

        self.last_quote = {
            "order": order,
            "profile": profile,
            "material": self.order_material.get(),
            "color": color,
            "infill_percent": infill_percent,
            "print_quality": print_quality,
            "note": self.additional_note.get().strip(),
            "result": result,
            "is_expedited": self.is_expedited.get(),
        }

        money = lambda value: f"{value:.2f} 元"
        self.result_vars["order_type"].set(result.order_type)
        self.result_vars["quote_time"].set(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.result_vars["material"].set(self.order_material.get())
        self.result_vars["color"].set(color)
        self.result_vars["infill"].set(infill_label)
        self.result_vars["print_quality"].set(quality_label)
        self.result_vars["hours"].set(f"{order['hours']:g} h")
        self.result_vars["weight"].set(f"{order['weight']:g} g")
        self.result_vars["plates"].set(f"{order['plates']:g} 盘")
        self.result_vars["note"].set(self.additional_note.get().strip() or "无")
        info = (
            f"{self.order_material.get()}   |   颜色：{color}   |   填充：{infill_label}   |   "
            f"打印质量：{quality_label}   |   总加工时长：{order['hours']:g} h   |   "
            f"消耗量：{order['weight']:g} g   |   {order['plates']:g} 盘"
        )
        if self.additional_note.get().strip():
            info += f"   |   备注：{self.additional_note.get().strip()}"
        self.result_vars["order_info"].set(info)
        self.result_vars["steps"].set(
            f"所用配置：{self.order_material.get()}\n"
            f"打印要求：填充 {infill_label}，打印质量 {quality_label}（仅随订单记录，不参与计价）\n"
            f"1. 真实基础成本 = (({profile['power']:g} kW × {profile['cost_electricity']:g} 元/度 + "
            f"{profile['cost_machine']:g} 元/h) × {order['hours']:g} h) + "
            f"{profile['cost_material']:g} 元/g × {order['weight']:g} g = {result.actual_base:.2f} 元\n"
            f"2. 对外计价基础 = (({profile['power']:g} kW × {profile['quote_electricity']:g} 元/度 + "
            f"{profile['quote_machine']:g} 元/h) × {order['hours']:g} h) + "
            f"{profile['quote_material']:g} 元/g × {order['weight']:g} g = {result.quote_base:.2f} 元\n"
            f"3. 附加费用 = 加急费 {result.expedite_fee:.2f} + "
            f"其他费用 {result.other_fee:.2f} + 批次服务费 {result.batch_fee:.2f} = "
            f"{result.expedite_fee + result.other_fee + result.batch_fee:.2f} 元\n"
            f"4. 最终报价 = max(报价小计 {result.quote_subtotal:.2f}, 最低计价基数 {profile['minimum_base']:g}) "
            f"× (1 + 附加利润率 {profile['profit_rate']:.0%}) = {result.final_price:.2f} 元"
        )
        for key, value in (("actual_base", result.actual_base), ("quote_base", result.quote_base),
                           ("expedite_fee", result.expedite_fee), ("other_fee", result.other_fee),
                           ("batch_fee", result.batch_fee),
                           ("actual_total", result.actual_total), ("quote_subtotal", result.quote_subtotal),
                           ("pricing_base", result.pricing_base), ("final_price", result.final_price),
                           ("profit", result.profit)):
            self.result_vars[key].set(money(value))

    def _invalidate_quote(self, *_: object) -> None:
        if getattr(self, "last_quote", None) is None:
            return
        self.last_quote = None
        for variable in self.result_vars.values():
            variable.set("—")
        self.statistics_notice.set("订单信息已修改，请重新计算报价。")

    def clear_order(self) -> None:
        self.statistics_notice.set("")
        self.last_quote = None
        self.order_vars["hours"].set("")
        self.order_vars["weight"].set("")
        self.order_vars["plates"].set("1")
        self.order_vars["other_fee"].set("0")
        self.order_material.set(next(iter(self.profiles)))
        self.order_color.set("")
        self.order_infill.set(str(DEFAULT_INFILL_PERCENT))
        self.order_quality.set(PRINT_QUALITY_LABELS[DEFAULT_PRINT_QUALITY])
        self.is_expedited.set(False)
        self.additional_note.set("")
        for variable in self.result_vars.values():
            variable.set("—")
        if self.editing_order_no is not None:
            self._set_editing_order(None)
        self.entry_hours.focus_set()
