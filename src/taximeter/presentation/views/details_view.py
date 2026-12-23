import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import json
import re
from pathlib import Path


class DetailsViewMixin:
    def _build_details_tab(self, parent: ttk.Frame) -> None:
        process = ttk.LabelFrame(parent, text="计算过程", style="Card.TLabelframe")
        process.pack(fill="x", pady=(0, 12))
        ttk.Label(
            process,
            textvariable=self.result_vars["steps"],
            justify="left",
            wraplength=790,
        ).pack(anchor="w")

        details = ttk.LabelFrame(parent, text="内部核算明细（仅内部查看）", style="Card.TLabelframe")
        details.pack(fill="both", expand=True)
        ttk.Label(details, text="费用说明：加急费、其他附加费用和批次服务费会同时计入成本与报价；利润 = 客户应付金额 − 本单实际支出。", style="Hint.TLabel", wraplength=780).grid(row=0, column=0, columnspan=3, pady=(0, 8), sticky="w")
        for column in range(3):
            details.columnconfigure(column, weight=1, uniform="summary")

        quote_column = self._summary_column(details, "最终报价", (
            ("对外计价基础（材料 + 电价 + 折旧）", "quote_base"),
            ("加急费（加急时）", "expedite_fee"),
            ("其他附加费用（手动填写）", "other_fee"),
            ("批次服务费（盘费 × 盘数）", "batch_fee"),
            ("报价小计（计价基础 + 费用）", "quote_subtotal"),
            ("计价基数（报价 / 最低基数取高）", "pricing_base"),
            ("最终报价（计价基数 ×（1+附加利润率））", "final_price"),
        ))
        quote_column.grid(row=1, column=0, padx=(0, 8), sticky="nsew")

        cost_column = self._summary_column(details, "真实成本", (
            ("真实基础成本（耗材 + 电费 + 折旧）", "actual_base"),
            ("加急费（加急人工 / 服务）", "expedite_fee"),
            ("其他附加费用（手动填写）", "other_fee"),
            ("批次服务费（多盘服务）", "batch_fee"),
            ("真实总成本（基础成本 + 费用）", "actual_total"),
        ))
        cost_column.grid(row=1, column=1, padx=4, sticky="nsew")

        profit_column = self._summary_column(details, "利润", (
            ("最终报价（客户应付）", "final_price"),
            ("减真实总成本（实际支出）", "actual_total"),
            ("预计净利润（报价 − 成本）", "profit"),
        ))
        profit_column.grid(row=1, column=2, padx=(8, 0), sticky="nsew")

    def _summary_column(self, parent: ttk.Widget, title: str, items: tuple[tuple[str, str], ...]) -> ttk.LabelFrame:
        column = ttk.LabelFrame(parent, text=title, style="Card.TLabelframe")
        for row, (label, key) in enumerate(items):
            ttk.Label(column, text=f"{label}：", style="ResultName.TLabel", justify="left", wraplength=165).grid(row=row, column=0, pady=5, sticky="w")
            ttk.Label(column, textvariable=self.result_vars[key]).grid(row=row, column=1, padx=(6, 0), pady=5, sticky="e")
        return column
