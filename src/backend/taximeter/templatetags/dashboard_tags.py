from decimal import Decimal

from django import template
from django.db.models import Count, F, Q, Sum
from django.urls import reverse
from django.utils import timezone

from taximeter.models import MaterialColorInventory, PrintOrder
from accounts.permissions import has_business_perm


register = template.Library()


def _age_text(moment):
    minutes = max(0, int((timezone.now() - moment).total_seconds() // 60))
    if minutes < 60:
        return f"已等待 {minutes} 分钟"
    hours = minutes // 60
    if hours < 24:
        return f"已等待 {hours} 小时"
    return f"已等待 {hours // 24} 天"


def _settlement_values(order):
    try:
        quote_subtotal = Decimal(
            str(order.calculation_detail.get("base_amount", order.estimated_price))
        )
    except (TypeError, ValueError, ArithmeticError):
        quote_subtotal = order.estimated_price
    return {
        "revenue": order.estimated_price,
        "guaranteed_profit": order.estimated_price - quote_subtotal,
        "maximum_profit": order.estimated_price - order.actual_cost,
    }


@register.simple_tag(takes_context=True)
def load_dashboard_data(context):
    user = context["request"].user
    can_view_orders = has_business_perm(user, "view_order")
    can_view_inventory = has_business_perm(user, "view_inventory")
    can_view_finance = has_business_perm(user, "view_financial_reports")
    today = timezone.localdate()
    month_start = today.replace(day=1)
    active_orders = (
        PrintOrder.objects.filter(deleted_at__isnull=True)
        if can_view_orders or can_view_finance
        else PrintOrder.objects.none()
    )

    status_counts = {
        PrintOrder.Status.PENDING: 0,
        PrintOrder.Status.CONFIRMED: 0,
        PrintOrder.Status.PRINTING: 0,
    }
    today_completed_count = 0
    today_revenue = None
    if can_view_orders or can_view_finance:
        order_totals = active_orders.aggregate(
            pending=Count("pk", filter=Q(status=PrintOrder.Status.PENDING)),
            confirmed=Count("pk", filter=Q(status=PrintOrder.Status.CONFIRMED)),
            printing=Count("pk", filter=Q(status=PrintOrder.Status.PRINTING)),
            today_completed=Count(
                "pk",
                filter=Q(status=PrintOrder.Status.COMPLETED, completed_at__date=today),
            ),
            today_revenue=Sum(
                "estimated_price",
                filter=Q(status=PrintOrder.Status.COMPLETED, completed_at__date=today),
            ),
        )
        status_counts = {
            PrintOrder.Status.PENDING: order_totals["pending"],
            PrintOrder.Status.CONFIRMED: order_totals["confirmed"],
            PrintOrder.Status.PRINTING: order_totals["printing"],
        }
        today_completed_count = order_totals["today_completed"]
        if can_view_finance:
            today_revenue = order_totals["today_revenue"] or Decimal("0")

    warning_inventory = list(
        MaterialColorInventory.objects.filter(
            is_active=True,
            stock_grams__lte=F("low_stock_threshold_grams"),
        )
        .select_related("material")
        .order_by("stock_grams", "material__display_order", "color")
    ) if can_view_inventory else []

    task_specs = (
        (
            PrintOrder.Status.PENDING,
            "高优先级",
            "核对参数与报价",
            "确认订单",
            "order_management_managedorder_confirm",
            "pending",
        ),
        (
            PrintOrder.Status.CONFIRMED,
            "待打印",
            "参数已确认，等待安排生产",
            "开始打印",
            "order_management_managedorder_start",
            "confirmed",
        ),
        (
            PrintOrder.Status.PRINTING,
            "生产中",
            "打印正在进行，请关注进度",
            "标记完成",
            "order_management_managedorder_complete",
            "printing",
        ),
    )
    tasks = []
    for status, priority, description, action, route_name, css_class in task_specs:
        required_permission = {
            PrintOrder.Status.PENDING: "confirm_order",
            PrintOrder.Status.CONFIRMED: "start_printing",
            PrintOrder.Status.PRINTING: "complete_order",
        }[status]
        if not can_view_orders or not has_business_perm(user, required_permission):
            continue
        for order in active_orders.filter(status=status).select_related("material").order_by("created_at")[:4]:
            tasks.append(
                {
                    "kind": "order",
                    "priority": priority,
                    "description": description,
                    "action": action,
                    "css_class": css_class,
                    "title": f"订单 {order.order_number}",
                    "detail": (
                        f"{order.material.name} · {order.color} · "
                        f"预计 {order.print_hours:g} 小时"
                    ),
                    "age": _age_text(order.updated_at),
                    "url": reverse(f"admin:{route_name}", args=[order.pk]),
                    "tab_name": f"{action} · {order.order_number}",
                }
            )
    for inventory in warning_inventory[:3]:
        tasks.append(
            {
                "kind": "inventory",
                "priority": "库存预警",
                "description": "当前余量已低于预警值",
                "action": "查看库存",
                "css_class": "inventory",
                "title": f"{inventory.material.name} · {inventory.color}",
                "detail": (
                    f"剩余 {inventory.stock_grams:g}g · "
                    f"预警值 {inventory.low_stock_threshold_grams:g}g"
                ),
                "age": "需要及时补充" if inventory.stock_grams else "当前已缺货",
                "url": reverse("admin:material_management_managedcolorinventory_changelist"),
                "tab_name": "颜色管理",
            }
        )
    tasks = tasks[:6]

    month_orders = list(
        active_orders.filter(
            status=PrintOrder.Status.COMPLETED,
            completed_at__date__range=(month_start, today),
        )
        .only("estimated_price", "actual_cost", "calculation_detail")
        .order_by("-completed_at")
    ) if can_view_finance else []
    month_totals = {
        "count": len(month_orders),
        "revenue": Decimal("0"),
        "guaranteed_profit": Decimal("0"),
        "maximum_profit": Decimal("0"),
    }
    for order in month_orders:
        values = _settlement_values(order)
        for key in ("revenue", "guaranteed_profit", "maximum_profit"):
            month_totals[key] += values[key]

    recent_activity = []
    activity_copy = {
        PrintOrder.Status.PENDING: ("创建了待确认订单", "pending"),
        PrintOrder.Status.CONFIRMED: ("订单参数已确认", "confirmed"),
        PrintOrder.Status.PRINTING: ("订单开始打印", "printing"),
        PrintOrder.Status.COMPLETED: ("订单已完成打印", "completed"),
        PrintOrder.Status.CANCELLED: ("订单已取消", "cancelled"),
    }
    recent_source = active_orders if can_view_orders else PrintOrder.objects.none()
    for order in recent_source.select_related("created_by").order_by("-updated_at")[:6]:
        activity_label, activity_class = activity_copy[order.status]
        recent_activity.append(
            {
                "time": timezone.localtime(order.updated_at),
                "label": activity_label,
                "css_class": activity_class,
                "order_number": order.order_number,
                "operator": order.created_by.get_username() if order.created_by else "访客 / 系统",
                "url": reverse("admin:order_management_managedorder_change", args=[order.pk]),
            }
        )

    return {
        "today": today,
        "status_counts": status_counts,
        "today_completed_count": today_completed_count,
        "today_revenue": today_revenue,
        "warning_count": len(warning_inventory),
        "warning_inventory": warning_inventory[:5],
        "tasks": tasks,
        "task_count": sum(status_counts.values()) + len(warning_inventory),
        "month": month_totals,
        "recent_activity": recent_activity,
        "can_view_orders": can_view_orders,
        "can_view_inventory": can_view_inventory,
        "can_view_finance": can_view_finance,
    }
