import csv
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from accounts.audit import AuditModelAdminMixin, record_audit
from accounts.models import AuditEvent
from accounts.permissions import has_business_perm
from taximeter.models import OrderAttachment, PricingRule
from taximeter.serializers import calculate_quote, generate_order_number
from .models import ManagedAttachment, ManagedOrder, OrderAnalytics, OrderOverview, RecycledOrder


def format_print_duration(value):
    hours = int(value)
    minutes = int(
        ((value - Decimal(hours)) * 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if minutes == 60:
        hours += 1
        minutes = 0
    if not minutes:
        return f"{hours} 小时"
    if not hours:
        return f"{minutes} 分钟"
    return f"{hours} 小时 {minutes} 分"


def order_settlement_values(order):
    try:
        quote_subtotal = Decimal(str(order.calculation_detail.get("base_amount", order.estimated_price)))
    except (TypeError, ValueError, ArithmeticError):
        quote_subtotal = order.estimated_price
    return {
        "revenue": order.estimated_price,
        "actual_cost": order.actual_cost,
        "guaranteed_profit": order.estimated_price - quote_subtotal,
        "maximum_profit": order.estimated_price - order.actual_cost,
    }


ORDER_TRANSITIONS = {
    "confirm": {
        "from": ManagedOrder.Status.PENDING,
        "to": ManagedOrder.Status.CONFIRMED,
        "title": "确认订单",
        "heading": "确认接受这笔订单？",
        "description": "确认后订单进入待打印阶段，下一步是开始打印。",
        "button": "确认订单",
        "message": "已确认",
        "permission": "confirm_order",
    },
    "start": {
        "from": ManagedOrder.Status.CONFIRMED,
        "to": ManagedOrder.Status.PRINTING,
        "title": "开始打印",
        "heading": "确认开始打印？",
        "description": "开始后订单状态将变为“打印中”，打印结束后再标记完成。",
        "button": "开始打印",
        "message": "已开始打印",
        "permission": "start_printing",
    },
    "complete": {
        "from": ManagedOrder.Status.PRINTING,
        "to": ManagedOrder.Status.COMPLETED,
        "title": "完成打印",
        "heading": "确认打印已经完成？",
        "description": "完成后订单进入终态，表示模型已经打印完毕。",
        "button": "标记已完成",
        "message": "已完成打印",
        "permission": "complete_order",
    },
    "cancel": {
        "from": (ManagedOrder.Status.PENDING, ManagedOrder.Status.CONFIRMED, ManagedOrder.Status.PRINTING),
        "to": ManagedOrder.Status.CANCELLED,
        "title": "取消订单",
        "heading": "确认取消这笔订单？",
        "description": "取消后订单进入终态，不能继续推进打印流程。",
        "button": "确认取消",
        "message": "已取消",
        "permission": "cancel_order",
    },
}


class PrintDurationWidget(forms.MultiWidget):
    def __init__(self, attrs=None):
        widgets = (
            forms.NumberInput(
                attrs={"min": 0, "step": 1, "inputmode": "numeric", "aria-label": "打印小时数"}
            ),
            forms.NumberInput(
                attrs={"min": 0, "max": 59, "step": 1, "inputmode": "numeric", "aria-label": "打印分钟数"}
            ),
        )
        super().__init__(widgets, attrs)

    def render(self, name, value, attrs=None, renderer=None):
        context = self.get_context(name, value, attrs)["widget"]
        parts = []
        for index, widget in enumerate(context["subwidgets"]):
            widget_html = renderer.render(widget["template_name"], {"widget": widget})
            unit = "小时" if index == 0 else "分钟"
            parts.append(
                format_html(
                    '<span class="order-duration-part">{}<b>{}</b></span>',
                    mark_safe(widget_html),
                    unit,
                )
            )
        return format_html('<div class="order-duration-input">{}</div>', mark_safe("".join(parts)))

    def decompress(self, value):
        if value in (None, ""):
            return [None, None]
        duration = Decimal(value)
        hours = int(duration)
        minutes = int(
            ((duration - Decimal(hours)) * 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        if minutes == 60:
            hours += 1
            minutes = 0
        return [hours, minutes]


class PrintDurationField(forms.MultiValueField):
    widget = PrintDurationWidget

    def __init__(self, *args, **kwargs):
        fields = (
            forms.IntegerField(min_value=0, required=False),
            forms.IntegerField(min_value=0, max_value=59, required=False),
        )
        super().__init__(fields=fields, require_all_fields=False, *args, **kwargs)

    def compress(self, data_list):
        if not data_list or all(value in (None, "") for value in data_list):
            raise forms.ValidationError("请输入打印时长。")
        hours = Decimal(data_list[0] or 0)
        minutes = Decimal(data_list[1] or 0)
        duration = hours + minutes / Decimal(60)
        return duration.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ManagedOrderForm(forms.ModelForm):
    print_hours = PrintDurationField(label="打印时长")

    class Meta:
        model = ManagedOrder
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance or not self.instance.pk or "status" not in self.fields:
            return
        allowed_statuses = {
            ManagedOrder.Status.PENDING: (ManagedOrder.Status.PENDING, ManagedOrder.Status.CONFIRMED, ManagedOrder.Status.CANCELLED),
            ManagedOrder.Status.CONFIRMED: (ManagedOrder.Status.CONFIRMED, ManagedOrder.Status.PRINTING, ManagedOrder.Status.CANCELLED),
            ManagedOrder.Status.PRINTING: (ManagedOrder.Status.PRINTING, ManagedOrder.Status.COMPLETED, ManagedOrder.Status.CANCELLED),
            ManagedOrder.Status.COMPLETED: (ManagedOrder.Status.COMPLETED,),
            ManagedOrder.Status.CANCELLED: (ManagedOrder.Status.CANCELLED,),
        }.get(self.instance.status, (self.instance.status,))
        self.fields["status"].choices = [
            choice for choice in ManagedOrder.Status.choices if choice[0] in allowed_statuses
        ]


class OrderAttachmentInline(admin.TabularInline):
    model = OrderAttachment
    extra = 0
    fields = ("kind", "original_name", "file_link", "uploaded_at")
    readonly_fields = fields
    can_delete = False

    @admin.display(description="附件")
    def file_link(self, obj):
        if not obj.pk or not obj.file:
            return "-"
        return format_html(
            '<a href="{}" target="_blank">查看 / 下载</a>',
            reverse("admin:order_management_managedattachment_download", args=[obj.pk]),
        )

    def has_add_permission(self, request, obj=None):
        return has_business_perm(request.user, "upload_order_attachment")

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_order_attachment")


@admin.register(OrderOverview)
class OrderOverviewAdmin(admin.ModelAdmin):
    change_list_template = "admin/order_management/overview.html"

    class Media:
        css = {"all": ("/static/admin/order_management.css?v=20260817-22",)}

    def changelist_view(self, request, extra_context=None):
        if not has_business_perm(request.user, "view_order"):
            raise PermissionDenied
        active_orders = ManagedOrder.objects.filter(deleted_at__isnull=True)
        summary = active_orders.aggregate(
            total=Count("pk"),
            pending=Count("pk", filter=Q(status=ManagedOrder.Status.PENDING)),
            confirmed=Count("pk", filter=Q(status=ManagedOrder.Status.CONFIRMED)),
            printing=Count("pk", filter=Q(status=ManagedOrder.Status.PRINTING)),
            completed=Count("pk", filter=Q(status=ManagedOrder.Status.COMPLETED)),
            cancelled=Count("pk", filter=Q(status=ManagedOrder.Status.CANCELLED)),
        )
        summary["attention"] = summary["pending"] + summary["confirmed"] + summary["printing"]
        today = timezone.localdate()
        month_start = today.replace(day=1)
        can_view_finance = has_business_perm(request.user, "view_financial_reports")
        month_completed_count = 0
        month_revenue = None
        if can_view_finance:
            month_stats = active_orders.filter(
                status=ManagedOrder.Status.COMPLETED,
                completed_at__date__range=(month_start, today),
            ).aggregate(
                count=Count("pk"),
                revenue=Sum("estimated_price"),
            )
            month_completed_count = month_stats["count"]
            month_revenue = month_stats["revenue"] or Decimal("0")
        recent_orders = []
        for order in active_orders.select_related("material").order_by("-created_at")[:6]:
            action_label = "查看详情"
            action_class = "view"
            action_url = reverse("admin:order_management_managedorder_change", args=[order.pk])
            if order.status == ManagedOrder.Status.PENDING:
                action_label = "确认订单"
                action_class = "confirm"
                action_url = reverse("admin:order_management_managedorder_confirm", args=[order.pk])
                if not has_business_perm(request.user, "confirm_order"):
                    action_label, action_url, action_class = "查看详情", reverse("admin:order_management_managedorder_change", args=[order.pk]), "view"
            elif order.status == ManagedOrder.Status.CONFIRMED:
                action_label = "开始打印"
                action_class = "start"
                action_url = reverse("admin:order_management_managedorder_start", args=[order.pk])
                if not has_business_perm(request.user, "start_printing"):
                    action_label, action_url, action_class = "查看详情", reverse("admin:order_management_managedorder_change", args=[order.pk]), "view"
            elif order.status == ManagedOrder.Status.PRINTING:
                action_label = "标记完成"
                action_class = "complete"
                action_url = reverse("admin:order_management_managedorder_complete", args=[order.pk])
                if not has_business_perm(request.user, "complete_order"):
                    action_label, action_url, action_class = "查看详情", reverse("admin:order_management_managedorder_change", args=[order.pk]), "view"
            recent_orders.append(
                {
                    "order": order,
                    "duration": format_print_duration(order.print_hours),
                    "created_at": timezone.localtime(order.created_at),
                    "action_label": action_label,
                    "action_class": action_class,
                    "action_url": action_url,
                }
            )
        context = {
            **self.admin_site.each_context(request),
            "title": "订单总览",
            "summary": summary,
            "attachment_count": ManagedAttachment.objects.count() if has_business_perm(request.user, "view_order_attachment") else None,
            "recycled_count": RecycledOrder.objects.filter(deleted_at__isnull=False).count(),
            "recent_orders": recent_orders,
            "month_completed_count": month_completed_count,
            "month_revenue": month_revenue,
            "can_view_finance": can_view_finance,
            "can_view_quote": has_business_perm(request.user, "view_quote"),
            "can_view_attachments": has_business_perm(request.user, "view_order_attachment"),
            **(extra_context or {}),
        }
        return TemplateResponse(request, self.change_list_template, context)

    def get_model_perms(self, request):
        return {"view": has_business_perm(request.user, "view_order")}

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_order")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OrderAnalytics)
class OrderAnalyticsAdmin(admin.ModelAdmin):
    change_list_template = "admin/order_management/analytics.html"

    class Media:
        css = {"all": ("/static/admin/order_management.css?v=20260817-22",)}

    def get_urls(self):
        return [
            path("export/", self.admin_site.admin_view(self.export_csv), name="order_management_orderanalytics_export")
        ] + super().get_urls()

    def export_csv(self, request):
        if not has_business_perm(request.user, "export_financial_data"):
            raise PermissionDenied
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="order-finance.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(("订单号", "客户", "完成时间", "报价", "实际成本", "利润"))
        queryset = OrderAnalytics.objects.filter(
            status=OrderAnalytics.Status.COMPLETED, deleted_at__isnull=True
        ).order_by("-completed_at")
        row_count = 0
        for order in queryset.iterator(chunk_size=1000):
            row_count += 1
            writer.writerow((
                order.order_number, order.customer_name,
                timezone.localtime(order.completed_at).strftime("%Y-%m-%d %H:%M:%S") if order.completed_at else "",
                order.estimated_price, order.actual_cost, order.profit,
            ))
        record_audit(request, "导出经营数据", OrderAnalytics(), {"rows": row_count})
        return response

    def changelist_view(self, request, extra_context=None):
        if not has_business_perm(request.user, "view_financial_reports"):
            raise PermissionDenied
        today = timezone.localdate()
        default_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)

        def parse_date(value, fallback):
            try:
                return date.fromisoformat(value) if value else fallback
            except ValueError:
                return fallback

        allowed_day_ranges = (3, 5, 7, 15, 30)
        try:
            selected_days = int(request.GET.get("days", 30))
        except (TypeError, ValueError):
            selected_days = 30
        if selected_days not in allowed_day_ranges:
            selected_days = 30

        if "days" in request.GET:
            start_date = today - timedelta(days=selected_days - 1)
            end_date = today
        else:
            start_date = parse_date(request.GET.get("start"), default_start)
            end_date = parse_date(request.GET.get("end"), today)
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        if "days" in request.GET:
            active_period = "days"
        elif start_date == today and end_date == today:
            active_period = "today"
        elif start_date == week_start and end_date == today:
            active_period = "week"
        elif start_date == month_start and end_date == today:
            active_period = "month"
        elif start_date == year_start and end_date == today:
            active_period = "year"
        else:
            active_period = "custom"

        orders = list(
            OrderAnalytics.objects.filter(
                status=OrderAnalytics.Status.COMPLETED,
                deleted_at__isnull=True,
                completed_at__date__range=(start_date, end_date),
            )
            .select_related("material")
            .order_by("-completed_at")
        )
        totals = {
            "revenue": Decimal("0"),
            "actual_cost": Decimal("0"),
            "guaranteed_profit": Decimal("0"),
            "maximum_profit": Decimal("0"),
        }
        settlement_rows = []
        material_totals = {}
        color_totals = {}
        for order in orders:
            values = order_settlement_values(order)
            for key in totals:
                totals[key] += values[key]
            settlement_rows.append(
                {
                    "order": order,
                    "completed_at": timezone.localtime(order.completed_at),
                    **values,
                }
            )
            material_row = material_totals.setdefault(
                order.material.name,
                {
                    "name": order.material.name,
                    "count": 0,
                    "revenue": Decimal("0"),
                    "maximum_profit": Decimal("0"),
                },
            )
            material_row["count"] += 1
            material_row["revenue"] += values["revenue"]
            material_row["maximum_profit"] += values["maximum_profit"]

            color_name = order.color.strip() or "未填写颜色"
            color_row = color_totals.setdefault(
                color_name,
                {
                    "name": color_name,
                    "count": 0,
                    "revenue": Decimal("0"),
                    "maximum_profit": Decimal("0"),
                },
            )
            color_row["count"] += 1
            color_row["revenue"] += values["revenue"]
            color_row["maximum_profit"] += values["maximum_profit"]

        day_count = (end_date - start_date).days + 1
        if day_count <= 31:
            trend_map = {
                start_date + timedelta(days=offset): Decimal("0")
                for offset in range(day_count)
            }
            for row in settlement_rows:
                trend_map[row["completed_at"].date()] += row["revenue"]
            trend_rows = [
                {"label": day.strftime("%m-%d"), "revenue": revenue}
                for day, revenue in trend_map.items()
            ]
            trend_title = "每日结算收入"
        else:
            month_map = {}
            cursor = start_date.replace(day=1)
            while cursor <= end_date:
                month_map[(cursor.year, cursor.month)] = Decimal("0")
                cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
            for row in settlement_rows:
                completed = row["completed_at"]
                month_map[(completed.year, completed.month)] += row["revenue"]
            trend_rows = [
                {"label": f"{year}-{month:02d}", "revenue": revenue}
                for (year, month), revenue in month_map.items()
            ]
            trend_title = "每月结算收入"

        max_trend = max((row["revenue"] for row in trend_rows), default=Decimal("0"))
        for row in trend_rows:
            row["percent"] = round(float(row["revenue"] / max_trend * 100), 1) if max_trend else 0

        context = {
            **self.admin_site.each_context(request),
            "title": "经营统计",
            "start_date": start_date,
            "end_date": end_date,
            "week_start": week_start,
            "month_start": month_start,
            "year_start": year_start,
            "today": today,
            "selected_days": selected_days,
            "active_period": active_period,
            "order_count": len(orders),
            "totals": totals,
            "trend_rows": trend_rows,
            "trend_title": trend_title,
            "material_rows": sorted(
                material_totals.values(), key=lambda item: item["revenue"], reverse=True
            ),
            "color_rows": sorted(
                color_totals.values(), key=lambda item: item["revenue"], reverse=True
            ),
            "settlement_rows": settlement_rows[:20],
            "can_export": has_business_perm(request.user, "export_financial_data"),
            **(extra_context or {}),
        }
        return TemplateResponse(request, self.change_list_template, context)

    def get_model_perms(self, request):
        return {"view": has_business_perm(request.user, "view_financial_reports")}

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_financial_reports")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManagedOrder)
class ManagedOrderAdmin(admin.ModelAdmin):
    form = ManagedOrderForm
    change_list_template = "admin/order_management/managedorder/change_list.html"
    list_display = ("order_identity", "material_spec", "print_spec", "pricing_summary", "status_badge", "order_operation", "created_summary")
    list_filter = ("status", "material", "created_at")
    search_fields = ("order_number", "customer_name", "color", "notes")
    list_select_related = ("material", "created_by")
    ordering = ("-created_at",)
    list_per_page = 30
    inlines = (OrderAttachmentInline,)
    actions = None
    readonly_fields = (
        "order_number", "calculation_preview", "actual_cost_display", "profit_display",
        "created_by", "operation_history",
    )
    fieldsets = (
        ("订单信息", {"classes": ("order-section", "order-info-section"), "fields": ("order_number", "customer_name", "status", "created_by")}),
        ("打印参数", {"classes": ("order-section", "order-print-section"), "fields": ("material", "color", "print_hours", "material_grams", "spool_count", "notes")}),
        ("报价", {"classes": ("order-section", "order-quote-section"), "fields": ("estimated_price",)}),
        ("财务", {"classes": ("order-section", "order-finance-section"), "fields": ("actual_cost_display", "profit_display")}),
        ("计价明细", {"classes": ("order-section", "order-calculation-section"), "fields": ("calculation_preview",)}),
        ("操作记录", {"classes": ("order-section", "order-record-section"), "fields": ("operation_history",)}),
    )

    class Media:
        css = {"all": ("/static/admin/order_management.css?v=20260817-22",)}

    def get_queryset(self, request):
        return super().get_queryset(request).filter(deleted_at__isnull=True)

    def changelist_view(self, request, extra_context=None):
        summary = self.get_queryset(request).aggregate(
            total=Count("pk"),
            pending=Count("pk", filter=Q(status=ManagedOrder.Status.PENDING)),
            confirmed=Count("pk", filter=Q(status=ManagedOrder.Status.CONFIRMED)),
            printing=Count("pk", filter=Q(status=ManagedOrder.Status.PRINTING)),
            completed=Count("pk", filter=Q(status=ManagedOrder.Status.COMPLETED)),
        )
        return super().changelist_view(
            request,
            {
                "title": "订单列表",
                "order_summary": summary,
                "active_order_status": request.GET.get("status__exact", ""),
                **(extra_context or {}),
            },
        )

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_order")

    def has_add_permission(self, request):
        return has_business_perm(request.user, "create_order")

    def has_change_permission(self, request, obj=None):
        return has_business_perm(request.user, "change_order") or has_business_perm(
            request.user, "change_order_quote"
        )
    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        context = dict(extra_context or {})
        if object_id:
            context["title"] = "订单详情"
        else:
            context["title"] = "新建订单"
        return super().changeform_view(request, object_id, form_url, context)

    @admin.display(description="订单", ordering="order_number")
    def order_identity(self, obj):
        customer = obj.customer_name.strip() if obj.customer_name else "未填写客户"
        return format_html(
            '<span class="order-identity"><b>{}</b><small>{}</small></span>',
            obj.order_number,
            customer,
        )

    @admin.display(description="材料", ordering="material__name")
    def material_spec(self, obj):
        return format_html(
            '<span class="order-material"><b>{}</b><small>{}</small></span>',
            obj.material,
            obj.color,
        )

    @admin.display(description="打印时长", ordering="print_hours")
    def print_duration(self, obj):
        return format_print_duration(obj.print_hours)

    @admin.display(description="打印参数", ordering="print_hours")
    def print_spec(self, obj):
        return format_html(
            '<span class="order-print-spec"><b>{}</b><small>{} g · {} 盘</small></span>',
            self.print_duration(obj),
            f"{obj.material_grams:.0f}" if obj.material_grams == obj.material_grams.to_integral() else obj.material_grams,
            obj.spool_count,
        )

    @admin.display(description="金额", ordering="estimated_price")
    def pricing_summary(self, obj):
        profit_class = "positive" if obj.profit >= 0 else "negative"
        return format_html(
            '<span class="order-pricing"><b>¥ {}</b><small class="{}">利润 ¥ {}</small></span>',
            f"{obj.estimated_price:.2f}",
            profit_class,
            f"{obj.profit:.2f}",
        )

    @admin.display(description="报价", ordering="estimated_price")
    def quote_summary(self, obj):
        return format_html('<span class="order-pricing"><b>¥ {}</b></span>', f"{obj.estimated_price:.2f}")

    @admin.display(description="实际打印成本", ordering="actual_cost")
    def actual_cost_display(self, obj):
        return f"¥ {obj.actual_cost:.2f}" if obj else "-"

    @admin.display(description="订单利润")
    def profit_display(self, obj):
        return f"¥ {obj.profit:.2f}" if obj else "-"

    @admin.display(description="订单状态", ordering="status")
    def status_badge(self, obj):
        trash_badge = (
            format_html(
                '<span class="order-trash-state trashed">{}</span>',
                "已删除",
            )
            if obj.deleted_at
            else ""
        )
        return format_html(
            '<span class="order-state-stack"><span class="order-status order-status-{}">{}</span>{}</span>',
            obj.status,
            obj.get_status_display(),
            trash_badge,
        )

    @admin.display(description="")
    def operation_history(self, obj):
        if not obj:
            return "保存订单后显示操作记录"

        creator = obj.created_by.get_username() if obj.created_by else "访客提交"
        events = [("创建订单", creator, timezone.localtime(obj.created_at))]
        audit_events = AuditEvent.objects.filter(
            target_model=obj._meta.label_lower, target_id=str(obj.pk)
        ).order_by("created_at")
        events.extend(
            (event.action, event.actor_label or "系统", timezone.localtime(event.created_at))
            for event in audit_events
        )

        return format_html(
            '<div class="order-operation-history">'
            '<div class="order-operation-history-head"><span>操作内容</span><span>操作人 / 来源</span>'
            '<span>日期</span><span>时间</span></div>'
            "{}</div>",
            format_html_join(
                "",
                '<div class="order-operation-history-row"><b>{}</b><span>{}</span>'
                '<time>{}</time><time>{}</time></div>',
                (
                    (
                        action,
                        operator,
                        event_time.strftime("%Y-%m-%d"),
                        event_time.strftime("%H:%M:%S"),
                    )
                    for action, operator, event_time in events
                ),
            ),
        )

    @admin.display(description="回收站")
    def trash_state(self, obj):
        css_class = "trashed" if obj.deleted_at else "active"
        label = "已删除" if obj.deleted_at else "正常"
        return format_html('<span class="order-trash-state {}">{}</span>', css_class, label)

    @admin.display(description="单笔计价过程")
    def calculation_preview(self, obj):
        if not obj or not obj.calculation_detail:
            return "暂无计价明细"

        detail = obj.calculation_detail

        def decimal_value(key, fallback="0"):
            try:
                return Decimal(str(detail.get(key, fallback)))
            except (TypeError, ValueError, ArithmeticError):
                return Decimal("0")

        def compact(value, places=4):
            rendered = f"{value:.{places}f}"
            return rendered.rstrip("0").rstrip(".") or "0"

        rule = PricingRule.for_material(obj.material)
        material_cost_rate = decimal_value("material_cost_per_g", obj.material.material_cost_per_g)
        material_price_rate = decimal_value("material_price_per_g", obj.material.material_price_per_g)
        power_w = decimal_value("average_power_w", rule.average_power_w if rule else 0)
        electricity_cost_wh = decimal_value(
            "electricity_cost_per_wh", rule.electricity_cost_per_wh if rule else 0
        )
        electricity_price_wh = decimal_value(
            "electricity_price_per_wh", rule.electricity_price_per_wh if rule else 0
        )
        depreciation_cost_hour = decimal_value(
            "depreciation_cost_per_hour", rule.depreciation_cost_per_hour if rule else 0
        )
        depreciation_price_hour = decimal_value(
            "depreciation_price_per_hour", rule.depreciation_price_per_hour if rule else 0
        )
        service_fee_per_spool = decimal_value(
            "service_fee_per_spool", rule.service_fee_per_spool if rule else 0
        )

        material_charge = decimal_value("material_charge")
        electricity_charge = decimal_value("electricity_charge")
        depreciation_charge = decimal_value("depreciation_charge")
        service_fee = decimal_value("service_fee")
        base_amount = decimal_value("base_amount")
        total = decimal_value("total")
        actual_cost = decimal_value("actual_cost")
        profit_rate = decimal_value("profit_margin_percent")
        minimum_charge = decimal_value("minimum_charge")
        pricing_cost = material_charge + electricity_charge + depreciation_charge
        hours = obj.print_hours or Decimal("0")
        grams = obj.material_grams or Decimal("0")
        spools = Decimal(obj.spool_count or 0)
        power_kw = power_w / Decimal("1000")
        electricity_cost_kwh = electricity_cost_wh * Decimal("1000")
        electricity_price_kwh = electricity_price_wh * Decimal("1000")
        precise_pricing_cost = (
            (power_w * electricity_price_wh + depreciation_price_hour) * hours
            + material_price_rate * grams
        )
        precise_service_fee = service_fee_per_spool * spools
        quote_subtotal = precise_pricing_cost + precise_service_fee
        expected_profit = total - actual_cost
        pricing_profit = total - base_amount

        formula_rows = (
            (
                "01",
                "真实基础成本",
                f"(({compact(power_kw)} kW × {compact(electricity_cost_kwh)} 元/度 + "
                f"{compact(depreciation_cost_hour)} 元/h) × {compact(hours)} h) + "
                f"{compact(material_cost_rate)} 元/g × {compact(grams)} g",
                format_html('<strong>{}</strong>', f"¥ {actual_cost:.2f}"),
            ),
            (
                "02",
                "计价成本",
                f"(({compact(power_kw)} kW × {compact(electricity_price_kwh)} 元/度 + "
                f"{compact(depreciation_price_hour)} 元/h) × {compact(hours)} h) + "
                f"{compact(material_price_rate)} 元/g × {compact(grams)} g",
                format_html('<strong>{}</strong>', f"¥ {pricing_cost:.2f}"),
            ),
            (
                "03",
                "附加费用",
                f"{compact(service_fee_per_spool)} 元/盘 × {compact(spools)} 盘",
                format_html('<strong>{}</strong>', f"¥ {service_fee:.2f}"),
            ),
            (
                "04",
                "最终报价",
                f"max(报价小计 ¥ {compact(quote_subtotal, 4)} × (1 + 利润率 {compact(profit_rate)}%), "
                f"最低收费 ¥ {minimum_charge:.2f})",
                format_html(
                    '<strong>{}</strong><span class="order-profit-lines">'
                    '<small>保底利润 {}</small><small>最大可能利润 {}</small></span>',
                    f"¥ {total:.2f}",
                    f"¥ {pricing_profit:.2f}",
                    f"¥ {expected_profit:.2f}",
                ),
            ),
        )

        return format_html(
            '<div class="order-calculation">'
            '<div class="order-calculation-head"><span>所用配置</span><b>{} · {}</b>'
            '<small>依据订单提交时保存的计价结果还原</small></div>'
            '<div class="order-formula-list">{}</div>'
            '<p>以上内容依据订单提交时保存的计价结果展示。</p></div>',
            obj.material,
            detail.get("pricing_rule") or "未记录规则名称",
            format_html_join(
                "",
                '<div class="order-formula-row"><i>{}</i><b>{}</b><code>{}</code>'
                '<span class="order-formula-result">{}</span></div>',
                formula_rows,
            ),
        )

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        hidden = set()
        if not has_business_perm(request.user, "view_quote"):
            hidden.add("报价")
        if not has_business_perm(request.user, "view_calculation_detail"):
            hidden.add("计价明细")
        if not has_business_perm(request.user, "view_business_audit"):
            hidden.add("操作记录")
        result = []
        for title, options in fieldsets:
            if title in hidden:
                continue
            if title == "财务":
                fields = []
                if has_business_perm(request.user, "view_actual_cost"):
                    fields.append("actual_cost_display")
                if has_business_perm(request.user, "view_order_profit"):
                    fields.append("profit_display")
                if not fields:
                    continue
                options = {**options, "fields": tuple(fields)}
            result.append((title, options))
        return result

    def get_readonly_fields(self, request, obj=None):
        readonly = set(super().get_readonly_fields(request, obj))
        readonly.add("status")
        if obj and not has_business_perm(request.user, "change_order"):
            readonly.update(("customer_name", "material", "color", "print_hours", "material_grams", "spool_count", "notes", "status"))
        if not has_business_perm(request.user, "change_order_quote"):
            readonly.add("estimated_price")
        return tuple(readonly)

    def get_list_display(self, request):
        fields = list(super().get_list_display(request))
        if has_business_perm(request.user, "view_order_profit"):
            pass
        elif has_business_perm(request.user, "view_quote"):
            fields[fields.index("pricing_summary")] = "quote_summary"
        else:
            fields.remove("pricing_summary")
        fields[fields.index("order_operation")] = self._operation_column(request)
        return fields

    def _operation_column(self, request):
        def column(obj):
            return self.render_order_operation(request, obj)

        column.short_description = "操作"
        return column

    def has_delete_permission(self, request, obj=None):
        return False

    def render_order_operation(self, request, obj):
        action = "restore" if obj.deleted_at else "trash"
        label = "恢复" if obj.deleted_at else "移入回收站"
        action_url = reverse(f"admin:order_management_managedorder_{action}", args=[obj.pk])
        detail_url = reverse("admin:order_management_managedorder_change", args=[obj.pk])
        css_class = "restore" if obj.deleted_at else "trash"
        transition_link = ""
        if not obj.deleted_at:
            if obj.status == ManagedOrder.Status.PENDING and has_business_perm(request.user, "confirm_order"):
                transition_link = format_html(
                    '<a class="order-confirm-link" href="{}">确认订单</a>',
                    reverse("admin:order_management_managedorder_confirm", args=[obj.pk]),
                )
            elif obj.status == ManagedOrder.Status.CONFIRMED and has_business_perm(request.user, "start_printing"):
                transition_link = format_html(
                    '<a class="order-confirm-link start" href="{}">开始打印</a>',
                    reverse("admin:order_management_managedorder_start", args=[obj.pk]),
                )
            elif obj.status == ManagedOrder.Status.PRINTING and has_business_perm(request.user, "complete_order"):
                transition_link = format_html(
                    '<a class="order-confirm-link complete" href="{}">标记完成</a>',
                    reverse("admin:order_management_managedorder_complete", args=[obj.pk]),
                )
            if obj.status in (ManagedOrder.Status.PENDING, ManagedOrder.Status.CONFIRMED, ManagedOrder.Status.PRINTING) and has_business_perm(request.user, "cancel_order"):
                transition_link = format_html(
                    '{}<a class="order-confirm-link cancel" href="{}">取消订单</a>',
                    transition_link,
                    reverse("admin:order_management_managedorder_cancel", args=[obj.pk]),
                )
        trash_link = ""
        needed_permission = "restore_order" if obj.deleted_at else "trash_order"
        if has_business_perm(request.user, needed_permission):
            trash_link = format_html('<a class="order-operation {}" href="{}">{}</a>', css_class, action_url, label)
        return format_html(
            '<span class="order-actions">{}<a class="order-detail-link" href="{}">查看订单</a>{}</span>',
            transition_link, detail_url, trash_link,
        )

    @admin.display(description="操作")
    def order_operation(self, obj):
        """静态回退列；实际列表由 get_list_display 注入带请求权限的列。"""
        return format_html(
            '<a class="order-detail-link" href="{}">查看订单</a>',
            reverse("admin:order_management_managedorder_change", args=[obj.pk]),
        )

    @admin.display(description="创建时间", ordering="created_at")
    def created_summary(self, obj):
        created_at = timezone.localtime(obj.created_at)
        return format_html(
            '<span class="order-created"><b>{}</b><small>{}</small></span>',
            created_at.strftime("%Y-%m-%d"),
            created_at.strftime("%H:%M"),
        )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.order_number = generate_order_number()
            total, actual_cost, detail = calculate_quote(
                obj.material, obj.print_hours, obj.material_grams, obj.spool_count
            )
            obj.estimated_price = total
            obj.actual_cost = actual_cost
            obj.calculation_detail = detail
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        record_audit(request, "修改订单" if change else "创建订单", obj, {"fields": list(form.changed_data)})

    def get_urls(self):
        custom_urls = [
            path("<path:object_id>/confirm/", self.admin_site.admin_view(self.confirm_order), name="order_management_managedorder_confirm"),
            path("<path:object_id>/start/", self.admin_site.admin_view(self.start_printing), name="order_management_managedorder_start"),
            path("<path:object_id>/complete/", self.admin_site.admin_view(self.complete_order), name="order_management_managedorder_complete"),
            path("<path:object_id>/cancel/", self.admin_site.admin_view(self.cancel_order), name="order_management_managedorder_cancel"),
            path("<path:object_id>/trash/", self.admin_site.admin_view(self.trash_order), name="order_management_managedorder_trash"),
            path("<path:object_id>/restore/", self.admin_site.admin_view(self.restore_order), name="order_management_managedorder_restore"),
        ]
        return custom_urls + super().get_urls()

    def confirm_order(self, request, object_id):
        return self.transition_order(request, object_id, "confirm")

    def start_printing(self, request, object_id):
        return self.transition_order(request, object_id, "start")

    def complete_order(self, request, object_id):
        return self.transition_order(request, object_id, "complete")

    def cancel_order(self, request, object_id):
        return self.transition_order(request, object_id, "cancel")

    def transition_order(self, request, object_id, transition_name):
        order = self.get_object(request, object_id)
        if not order:
            raise PermissionDenied
        transition = ORDER_TRANSITIONS[transition_name]
        if not has_business_perm(request.user, transition["permission"]):
            raise PermissionDenied
        if request.method == "POST":
            allowed_from = transition["from"] if isinstance(transition["from"], tuple) else (transition["from"],)
            if order.status in allowed_from:
                previous = order.status
                with transaction.atomic():
                    order.status = transition["to"]
                    update_fields = ["status", "updated_at"]
                    if order.status == ManagedOrder.Status.COMPLETED and not order.completed_at:
                        order.completed_at = timezone.now()
                        update_fields.append("completed_at")
                    order.save(update_fields=update_fields)
                    record_audit(request, transition["title"], order, {"status": {"from": previous, "to": order.status}})
                self.message_user(
                    request,
                    f"订单 {order.order_number} {transition['message']}。",
                    messages.SUCCESS,
                )
            else:
                self.message_user(request, "订单当前状态不允许执行该操作。", messages.WARNING)
            return HttpResponseRedirect(reverse("admin:order_management_managedorder_changelist"))
        context = {
            **self.admin_site.each_context(request),
            "title": transition["title"],
            "opts": self.model._meta,
            "order": order,
            "duration": format_print_duration(order.print_hours),
            "transition": transition,
        }
        return TemplateResponse(request, "admin/order_management/confirm_order.html", context)

    def trash_order(self, request, object_id):
        order = self.get_object(request, object_id)
        return self._trash_restore_view(request, order, "trash")

    def restore_order(self, request, object_id):
        order = self.get_object(request, object_id)
        return self._trash_restore_view(request, order, "restore")

    def _trash_restore_view(self, request, order, action):
        permission = "trash_order" if action == "trash" else "restore_order"
        if not order or not has_business_perm(request.user, permission):
            raise PermissionDenied
        copy = {
            "trash": ("移入回收站", "确认将这笔订单移入回收站？", "订单可在回收站中恢复。", "移入回收站"),
            "restore": ("恢复订单", "确认恢复这笔订单？", "恢复后订单会重新出现在订单列表中。", "恢复订单"),
        }[action]
        if request.method == "POST":
            with transaction.atomic():
                if action == "trash" and not order.deleted_at:
                    order.move_to_trash()
                elif action == "restore" and order.deleted_at:
                    order.deleted_at = None
                    order.save(update_fields=["deleted_at", "updated_at"])
                record_audit(request, copy[0], order)
            self.message_user(request, f"订单 {order.order_number} 已{copy[0]}。", messages.SUCCESS)
            return HttpResponseRedirect(reverse("admin:order_management_managedorder_changelist"))
        context = {
            **self.admin_site.each_context(request), "title": copy[0], "opts": self.model._meta,
            "order": order, "duration": format_print_duration(order.print_hours),
            "transition": {"heading": copy[1], "description": copy[2], "button": copy[3]},
        }
        return TemplateResponse(request, "admin/order_management/confirm_order.html", context)

    @admin.action(description="将所选订单移入回收站")
    def move_orders_to_trash(self, request, queryset):
        count = queryset.filter(deleted_at__isnull=True).update(deleted_at=timezone.now(), updated_at=timezone.now())
        self.message_user(request, f"已将 {count} 个订单移入回收站。", messages.SUCCESS)

    @admin.action(description="恢复所选订单")
    def restore_orders(self, request, queryset):
        count = queryset.filter(deleted_at__isnull=False).update(deleted_at=None, updated_at=timezone.now())
        self.message_user(request, f"已恢复 {count} 个订单。", messages.SUCCESS)


@admin.register(RecycledOrder)
class RecycledOrderAdmin(admin.ModelAdmin):
    change_list_template = "admin/order_management/recycledorder/change_list.html"
    list_display = (
        "order_identity",
        "material_spec",
        "print_spec",
        "pricing_summary",
        "status_badge",
        "deleted_summary",
        "restore_operation",
    )
    list_display_links = None
    list_filter = ("status", "material", "deleted_at")
    search_fields = ("order_number", "customer_name", "color", "notes")
    list_select_related = ("material", "created_by")
    ordering = ("-deleted_at",)
    list_per_page = 30
    actions = None

    order_identity = ManagedOrderAdmin.order_identity
    material_spec = ManagedOrderAdmin.material_spec
    print_duration = ManagedOrderAdmin.print_duration
    print_spec = ManagedOrderAdmin.print_spec
    pricing_summary = ManagedOrderAdmin.pricing_summary
    status_badge = ManagedOrderAdmin.status_badge
    quote_summary = ManagedOrderAdmin.quote_summary

    def get_list_display(self, request):
        fields = list(super().get_list_display(request))
        if has_business_perm(request.user, "view_order_profit"):
            pass
        elif has_business_perm(request.user, "view_quote"):
            fields[fields.index("pricing_summary")] = "quote_summary"
        else:
            fields.remove("pricing_summary")
        if not has_business_perm(request.user, "restore_order"):
            fields.remove("restore_operation")
        return fields

    class Media:
        css = {"all": ("/static/admin/order_management.css?v=20260817-22",)}

    def get_queryset(self, request):
        return super().get_queryset(request).filter(deleted_at__isnull=False)

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_order")

    @admin.display(description="删除时间", ordering="deleted_at")
    def deleted_summary(self, obj):
        deleted_at = timezone.localtime(obj.deleted_at)
        return format_html(
            '<span class="order-created"><b>{}</b><small>{}</small></span>',
            deleted_at.strftime("%Y-%m-%d"),
            deleted_at.strftime("%H:%M"),
        )

    @admin.display(description="操作")
    def restore_operation(self, obj):
        url = reverse("admin:order_management_recycledorder_restore", args=[obj.pk])
        return format_html('<a class="order-operation restore" href="{}">恢复订单</a>', url)

    def get_urls(self):
        custom_urls = [
            path(
                "<path:object_id>/restore/",
                self.admin_site.admin_view(self.restore_order),
                name="order_management_recycledorder_restore",
            ),
        ]
        return custom_urls + super().get_urls()

    def restore_order(self, request, object_id):
        order = self.get_object(request, object_id)
        if not order or not has_business_perm(request.user, "restore_order"):
            raise PermissionDenied
        if request.method == "POST":
            with transaction.atomic():
                order.deleted_at = None
                order.save(update_fields=["deleted_at", "updated_at"])
                record_audit(request, "恢复订单", order)
            self.message_user(request, f"订单 {order.order_number} 已恢复。", messages.SUCCESS)
            return HttpResponseRedirect(reverse("admin:order_management_recycledorder_changelist"))
        context = {
            **self.admin_site.each_context(request), "title": "恢复订单", "opts": self.model._meta,
            "order": order, "duration": format_print_duration(order.print_hours),
            "transition": {"heading": "确认恢复这笔订单？", "description": "恢复后订单会重新出现在订单列表中。", "button": "恢复订单"},
        }
        return TemplateResponse(request, "admin/order_management/confirm_order.html", context)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManagedAttachment)
class ManagedAttachmentAdmin(AuditModelAdminMixin, admin.ModelAdmin):
    list_display = ("original_name", "kind", "order", "uploaded_at")
    list_filter = ("kind", "uploaded_at")
    search_fields = ("original_name", "order__order_number")
    readonly_fields = ("uploaded_at",)
    list_select_related = ("order",)

    class Media:
        css = {"all": ("/static/admin/order_management.css?v=20260817-22",)}

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_order_attachment")

    def has_add_permission(self, request):
        return has_business_perm(request.user, "upload_order_attachment")

    def has_change_permission(self, request, obj=None):
        return has_business_perm(request.user, "upload_order_attachment")

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path("<path:object_id>/download/", self.admin_site.admin_view(self.download_attachment), name="order_management_managedattachment_download")
        ] + super().get_urls()

    def download_attachment(self, request, object_id):
        if not has_business_perm(request.user, "download_order_attachment"):
            raise PermissionDenied
        attachment = self.get_object(request, object_id)
        if not attachment or not attachment.file:
            raise Http404
        return FileResponse(
            attachment.file.open("rb"), as_attachment=True,
            filename=attachment.original_name or attachment.file.name.rsplit("/", 1)[-1],
        )
