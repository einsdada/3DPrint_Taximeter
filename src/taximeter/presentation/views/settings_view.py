import tkinter as tk
from tkinter import ttk


class SettingsViewMixin:
    def _build_settings_tab(self, parent: ttk.Frame) -> None:
        self.profile_validation_notice = tk.StringVar()
        ttk.Label(
            parent, textvariable=self.profile_validation_notice, foreground="#b91c1c", wraplength=760
        ).pack(anchor="w", pady=(0, 6))
        selector = ttk.Frame(parent)
        selector.pack(fill="x", pady=(0, 10))
        ttk.Label(selector, text="当前编辑的耗材配置：").pack(side="left")
        self.edit_material_combo = ttk.Combobox(selector, textvariable=self.edit_material, values=tuple(self.profiles), state="readonly", width=12)
        self.edit_material_combo.pack(side="left")
        ttk.Button(selector, text="新增耗材", command=self._add_material).pack(side="left", padx=(10, 0))
        ttk.Button(selector, text="复制当前", command=self._copy_material).pack(side="left", padx=(6, 0))
        ttk.Button(selector, text="删除当前", command=self._delete_material).pack(side="left", padx=(6, 0))
        ttk.Label(selector, text="  参数修改后会自动保存。", style="Hint.TLabel").pack(side="left")

        self._settings_group(parent, "机器参数", (("平均功率（kW）", "power"),)).pack(fill="x")
        self._settings_group(parent, "成本参数", (
            ("耗材成本（元 / g）", "cost_material"), ("实际电价（元 / 度）", "cost_electricity"),
            ("机器折旧（元 / h）", "cost_machine"),
        )).pack(fill="x", pady=(10, 0))
        self._settings_group(parent, "计价参数", (
            ("耗材计价（元 / g）", "quote_material"), ("电价计价（元 / 度）", "quote_electricity"),
            ("折旧计价（元 / h）", "quote_machine"), ("附加利润率（0.30 = 30%）", "profit_rate"),
        )).pack(fill="x", pady=(10, 0))
        self._settings_group(parent, "订单规则", (
            ("最低计价基数（元）", "minimum_base"), ("每盘服务费（元）", "batch_fee"),
            ("加急费（元）", "expedite_fee"),
        )).pack(fill="x", pady=(10, 0))

    def _settings_group(self, parent: ttk.Frame, title: str, items: tuple[tuple[str, str], ...]) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=title, style="Card.TLabelframe")
        for index, (label, key) in enumerate(items):
            row, column = divmod(index, 2)
            col = column * 2
            ttk.Label(frame, text=label).grid(row=row, column=col, padx=(0, 8), pady=5, sticky="w")
            self._entry(frame, self.profile_vars[key], row, col + 1)
        return frame
