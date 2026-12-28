"""Pure filtering, sorting, and summarization for stored quote snapshots."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from ..domain.print_options import (
    format_infill,
    format_print_quality,
    infill_sort_value,
    print_quality_sort_value,
)

ALL_MATERIALS = "全部耗材"
DEFAULT_PAGE_SIZE = 100


def profit_rate(result) -> float:
    return result.profit / result.final_price if result.final_price else 0.0


def date_bounds(
    selection: str,
    start_text: str,
    end_text: str,
    today: date | None = None,
) -> tuple[date | None, date | None]:
    """Resolve a date-range selection to inclusive bounds."""
    today = today or date.today()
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
            start = datetime.strptime(start_text.strip(), "%Y-%m-%d").date()
            end = datetime.strptime(end_text.strip(), "%Y-%m-%d").date()
        except ValueError:
            return None, None
        return (start, end) if start <= end else (end, start)
    return None, None


def filter_orders(
    orders: list[dict],
    query: str = "",
    material: str = ALL_MATERIALS,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict]:
    query = query.strip().lower()
    items = []
    for item in orders:
        searchable = " ".join(
            (
                item["order_no"],
                item["material"],
                item.get("color", ""),
                item.get("note", ""),
                format_infill(item.get("infill_percent")),
                format_print_quality(item.get("print_quality")),
            )
        ).lower()
        if query and query not in searchable:
            continue
        if material != ALL_MATERIALS and item["material"] != material:
            continue
        if start_date and end_date:
            try:
                created_date = datetime.fromisoformat(item.get("created_at", "")).date()
            except ValueError:
                continue
            if not start_date <= created_date <= end_date:
                continue
        items.append(item)
    return items


def sort_value(item: dict, column: str):
    result = item["result"]
    order = item["order"]
    values = {
        "order_no": item["order_no"],
        "created_at": item.get("created_at", ""),
        "updated_at": item.get("updated_at", ""),
        "material": item["material"],
        "color": item.get("color", ""),
        "infill": infill_sort_value(item.get("infill_percent")),
        "quality": print_quality_sort_value(item.get("print_quality")),
        "hours": order["hours"],
        "weight": order["weight"],
        "plates": order["plates"],
        "quote": result.final_price,
        "cost": result.actual_total,
        "profit": result.profit,
        "profit_rate": profit_rate(result),
        "note": item.get("note", ""),
    }
    return values[column]


def sort_orders(orders: list[dict], column: str, reverse: bool = False) -> list[dict]:
    return sorted(orders, key=lambda item: sort_value(item, column), reverse=reverse)


def summarize(orders: list[dict]) -> dict[str, int | float]:
    rates = [profit_rate(item["result"]) for item in orders]
    total_quote = sum(item["result"].final_price for item in orders)
    total_cost = sum(item["result"].actual_total for item in orders)
    total_profit = sum(item["result"].profit for item in orders)
    return {
        "count": len(orders),
        "total_quote": total_quote,
        "total_cost": total_cost,
        "total_profit": total_profit,
        "overall_profit_rate": total_profit / total_quote if total_quote else 0.0,
        "average_profit_rate": sum(rates) / len(rates) if rates else 0.0,
    }


def latest_order_no(orders: list[dict]) -> str:
    if not orders:
        return ""
    return max(orders, key=lambda item: item.get("created_at", ""))["order_no"]


def paginate(orders: list[dict], page: int, page_size: int = DEFAULT_PAGE_SIZE) -> tuple[list[dict], int, int]:
    """Return the requested page, a clamped page number, and the page count."""
    page_size = max(1, page_size)
    page_count = max(1, (len(orders) + page_size - 1) // page_size)
    page = min(max(1, page), page_count)
    start = (page - 1) * page_size
    return orders[start:start + page_size], page, page_count
