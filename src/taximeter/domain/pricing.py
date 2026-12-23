"""3D 打印代打计价器：每种耗材拥有独立的完整报价配置。"""

from dataclasses import dataclass
from math import isfinite


PROFILE_FIELD_LABELS = {
    "power": "平均功率（kW）",
    "cost_material": "耗材成本（元 / g）",
    "cost_electricity": "实际电价（元 / 度）",
    "cost_machine": "机器折旧（元 / h）",
    "quote_material": "耗材计价（元 / g）",
    "quote_electricity": "电价计价（元 / 度）",
    "quote_machine": "折旧计价（元 / h）",
    "profit_rate": "附加利润率",
    "minimum_base": "最低计价基数（元）",
    "batch_fee": "每盘服务费（元）",
    "expedite_fee": "加急费（元）",
}


def validate_profile(profile: dict[str, float]) -> None:
    for key, label in PROFILE_FIELD_LABELS.items():
        if key not in profile:
            raise ValueError(f"缺少耗材参数：{label}。")
        value = profile[key]
        try:
            valid_number = isfinite(value)
        except TypeError:
            valid_number = False
        if not valid_number:
            raise ValueError(f"{label}必须是有限数字。")
        if value < 0:
            raise ValueError(f"{label}不能为负数。")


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
        if not all(isfinite(order[key]) for key in ("hours", "weight", "other_fee", "plates")):
            raise ValueError("打印时长、耗材重量、其他附加费用和打印盘数必须是有限数字。")
        if order["hours"] < 0 or order["weight"] < 0 or order["other_fee"] < 0:
            raise ValueError("打印时长、耗材重量和其他附加费用不能为负数。")
        if order["plates"] < 1 or not float(order["plates"]).is_integer():
            raise ValueError("打印盘数必须为大于等于 1 的整数。")
        validate_profile(profile)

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
