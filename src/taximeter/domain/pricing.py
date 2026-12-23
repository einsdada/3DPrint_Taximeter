"""3D 打印代打计价器：每种耗材拥有独立的完整报价配置。"""

from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk


APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[3]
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


