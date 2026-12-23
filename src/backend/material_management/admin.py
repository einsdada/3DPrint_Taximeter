import json

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F, Max, Prefetch
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from taximeter.models import MaterialColorInventory
from accounts.audit import AuditModelAdminMixin
from accounts.permissions import has_business_perm

from .models import ManagedColorInventory, ManagedMaterial, MaterialOverview


class ColorInventoryForm(forms.ModelForm):
    class Meta:
        model = MaterialColorInventory
        fields = "__all__"
        widgets = {
            "color_hex": forms.TextInput(attrs={"type": "color", "title": "选择显示颜色"}),
        }
def stock_status_html(obj):
    if not obj.is_active:
        label, css_class = "已停用", "inventory-status-muted"
    elif obj.stock_grams <= 0:
        label, css_class = "缺货", "inventory-status-empty"
    elif obj.stock_grams <= obj.low_stock_threshold_grams:
        label, css_class = "库存偏低", "inventory-status-low"
    else:
        label, css_class = "库存充足", "inventory-status-ok"
    return format_html('<span class="inventory-status {}">{}</span>', css_class, label)


def stock_progress_html(obj):
    if not obj or not obj.pk:
        return "保存后显示"
    return format_html(
        '<div class="inventory-progress" title="耗材余量 {}g / {} 盘总净重 {}g">'
        '<span><i style="width:{}%"></i></span><b>{}%</b>'
        '<small>{} / {}g</small></div>',
        obj.stock_grams,
        obj.spool_count,
        obj.total_capacity_grams,
        obj.stock_percent,
        obj.stock_percent,
        obj.stock_grams,
        obj.total_capacity_grams,
    )


@admin.register(MaterialOverview)
class MaterialOverviewAdmin(admin.ModelAdmin):
    change_list_template = "admin/material_management/overview.html"

    def get_urls(self):
        custom_urls = [
            path(
                "status/",
                self.admin_site.admin_view(self.overview_status_view),
                name="material_management_materialoverview_status",
            ),
            path(
                "reorder/",
                self.admin_site.admin_view(self.reorder_view),
                name="material_management_materialoverview_reorder",
            ),
        ]
        return custom_urls + super().get_urls()

    @staticmethod
    def _format_overview_version(material_count, material_latest, color_count, color_latest):
        material_latest = material_latest.isoformat() if material_latest else "none"
        color_latest = color_latest.isoformat() if color_latest else "none"
        return "|".join(
            (str(material_count), material_latest, str(color_count), color_latest)
        )

    @classmethod
    def overview_version(cls):
        material_state = ManagedMaterial.objects.aggregate(count=Count("pk"), latest=Max("updated_at"))
        color_state = MaterialColorInventory.objects.aggregate(count=Count("pk"), latest=Max("updated_at"))
        return cls._format_overview_version(
            material_state["count"],
            material_state["latest"],
            color_state["count"],
            color_state["latest"],
        )

    def overview_status_view(self, request):
        if not has_business_perm(request.user, "view_inventory"):
            raise PermissionDenied
        response = JsonResponse({"version": self.overview_version()})
        response["Cache-Control"] = "no-store"
        return response

    def reorder_view(self, request):
        if request.method != "POST":
            return HttpResponseBadRequest("仅支持 POST 请求。")
        if not has_business_perm(request.user, "reorder_material"):
            return HttpResponseForbidden("无权调整耗材顺序。")
        try:
            ordered_ids = [int(value) for value in json.loads(request.body).get("order", [])]
        except (TypeError, ValueError, json.JSONDecodeError):
            return HttpResponseBadRequest("排序数据格式不正确。")
        materials = list(ManagedMaterial.objects.only("pk", "display_order", "updated_at"))
        existing_ids = {item.pk for item in materials}
        if len(ordered_ids) != len(existing_ids) or set(ordered_ids) != existing_ids:
            return HttpResponseBadRequest("排序数据与当前耗材不一致，请刷新后重试。")
        now = timezone.now()
        materials_by_id = {item.pk: item for item in materials}
        with transaction.atomic():
            for position, material_id in enumerate(ordered_ids, start=1):
                material = materials_by_id[material_id]
                material.display_order = position
                material.updated_at = now
            ManagedMaterial.objects.bulk_update(materials, ("display_order", "updated_at"))
        return JsonResponse({"ok": True})

    def changelist_view(self, request, extra_context=None):
        if not has_business_perm(request.user, "view_inventory"):
            raise PermissionDenied
        materials = list(
            ManagedMaterial.objects.prefetch_related(
                Prefetch("color_inventories", queryset=MaterialColorInventory.objects.order_by("color"))
            )
        )
        material_cards = []
        total_stock = 0
        total_capacity = 0
        active_colors = 0
        low_stock_colors = 0
        empty_colors = 0

        for material in materials:
            colors = list(material.color_inventories.all())
            material_stock = sum((color.stock_grams for color in colors), 0)
            material_capacity = sum((color.total_capacity_grams for color in colors), 0)
            total_stock += material_stock
            total_capacity += material_capacity
            active_colors += sum(1 for color in colors if color.is_active)
            low_stock_count = sum(
                1 for color in colors
                if color.is_active and 0 < color.stock_grams <= color.low_stock_threshold_grams
            )
            empty_count = sum(1 for color in colors if color.is_active and color.stock_grams <= 0)
            low_stock_colors += low_stock_count
            empty_colors += empty_count
            material_cards.append(
                {
                    "id": material.pk,
                    "name": material.name,
                    "is_active": material.is_active,
                    "stock": material_stock,
                    "capacity": material_capacity,
                    "cost": material.material_cost_per_g,
                    "price": material.material_price_per_g,
                    "colors": colors,
                    "low_count": low_stock_count,
                    "empty_count": empty_count,
                }
            )

        for card in material_cards:
            card["stock_percent"] = (
                min(100, round(float(card["stock"] / card["capacity"] * 100)))
                if card["capacity"] else 0
            )
            for color in card["colors"]:
                if not color.is_active:
                    color.dashboard_status = "停用"
                    color.dashboard_status_class = "muted"
                elif color.stock_grams <= 0:
                    color.dashboard_status = "缺货"
                    color.dashboard_status_class = "empty"
                elif color.stock_grams <= color.low_stock_threshold_grams:
                    color.dashboard_status = "偏低"
                    color.dashboard_status_class = "low"
                else:
                    color.dashboard_status = "充足"
                    color.dashboard_status_class = "ok"

        all_colors = [color for card in material_cards for color in card["colors"]]
        total_colors = len(all_colors)
        active_materials = sum(1 for material in materials if material.is_active)
        overview_version = self._format_overview_version(
            len(materials),
            max((material.updated_at for material in materials), default=None),
            total_colors,
            max((color.updated_at for color in all_colors), default=None),
        )
        context = {
            **self.admin_site.each_context(request),
            "title": "耗材总览",
            "summary": {
                "materials": len(materials),
                "active_materials": active_materials,
                "colors": total_colors,
                "active_colors": active_colors,
                "total_stock": total_stock,
                "total_capacity": total_capacity,
                "low_stock_colors": low_stock_colors,
                "empty_colors": empty_colors,
                "healthy_colors": max(active_colors - low_stock_colors - empty_colors, 0),
                "active_percent": round(active_materials / len(materials) * 100) if materials else 0,
                "healthy_percent": round(max(active_colors - low_stock_colors - empty_colors, 0) / active_colors * 100) if active_colors else 0,
            },
            "material_cards": material_cards,
            "overview_version": overview_version,
            **(extra_context or {}),
        }
        return TemplateResponse(request, self.change_list_template, context)

    def get_model_perms(self, request):
        return {"view": has_business_perm(request.user, "view_inventory")}

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_inventory")

    def has_delete_permission(self, request, obj=None):
        return False


class ColorInventoryInline(admin.StackedInline):
    model = MaterialColorInventory
    form = ColorInventoryForm
    extra = 0
    fields = (
        ("color", "color_hex", "is_active"),
        ("spool_count", "stock_grams", "full_spool_weight_grams"),
        ("low_stock_threshold_grams", "stock_progress", "stock_status"),
    )
    readonly_fields = ("stock_progress", "stock_status")
    verbose_name = "颜色与库存"
    verbose_name_plural = "颜色与库存（可直接在此新增或调整）"

    @admin.display(description="库存状态")
    def stock_status(self, obj):
        if not obj.pk:
            return "保存后显示"
        return stock_status_html(obj)

    @admin.display(description="耗材余量")
    def stock_progress(self, obj):
        return stock_progress_html(obj)

    def has_add_permission(self, request, obj=None):
        return has_business_perm(request.user, "manage_material_color")

    def has_change_permission(self, request, obj=None):
        return any(
            has_business_perm(request.user, code)
            for code in ("manage_material_color", "adjust_inventory", "change_stock_threshold")
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManagedMaterial)
class ManagedMaterialAdmin(AuditModelAdminMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "color_overview",
        "color_count_display",
        "spool_count_display",
        "stock_overview",
        "material_cost_per_g",
        "material_price_per_g",
        "unit_margin_display",
        "is_active",
        "updated_at",
    )
    list_editable = ()
    list_filter = ("is_active",)
    search_fields = ("name", "color_inventories__color")
    ordering = ("display_order", "name")
    readonly_fields = ("created_at", "updated_at")
    inlines = (ColorInventoryInline,)
    fieldsets = (
        (
            "耗材设置",
            {
                "fields": (
                    ("name", "is_active"),
                    ("material_cost_per_g", "material_price_per_g"),
                ),
                "description": "设置访客可选的耗材类型及单克成本、计价；颜色和库存可在下方直接维护。",
            },
        ),
    )

    class Media:
        css = {"all": ("/static/admin/material_management.css?v=20260817-14",)}

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related(
            Prefetch("color_inventories", queryset=MaterialColorInventory.objects.order_by("color"))
        )

    @admin.display(description="颜色与库存")
    def color_overview(self, obj):
        inventories = list(obj.color_inventories.all())
        if not inventories:
            return format_html('<span class="inventory-empty-hint">尚未配置颜色</span>')
        rows = []
        for item in inventories:
            if not item.is_active:
                level = "muted"
            elif item.stock_grams <= 0:
                level = "empty"
            elif item.stock_grams <= item.low_stock_threshold_grams:
                level = "low"
            else:
                level = "ok"
            rows.append(
                (
                    level,
                    item.stock_percent,
                    item.color_hex,
                    item.color,
                    item.spool_count,
                    item.stock_grams,
                    item.total_capacity_grams,
                    item.stock_percent,
                )
            )
        return format_html(
            '<div class="color-inventory-stack">{}</div>',
            format_html_join(
                "",
                '<div class="color-inventory-item {}">'
                '<span class="color-inventory-fill" style="width:{}%"></span>'
                '<i style="background:{}"></i>'
                '<span class="color-inventory-copy"><b>{}</b><small>{}盘 · {} / {}g</small></span>'
                '<em>{}%</em></div>',
                rows,
            ),
        )

    @admin.display(description="库存概况")
    def stock_overview(self, obj):
        inventories = list(obj.color_inventories.all())
        total = sum((item.stock_grams for item in inventories), 0)
        total_capacity = sum((item.total_capacity_grams for item in inventories), 0)
        low_count = sum(
            1 for item in inventories
            if item.is_active and item.stock_grams <= item.low_stock_threshold_grams
        )
        if low_count:
            return format_html(
                '<span class="stock-summary"><b>{} / {}g</b><small class="stock-warning">{} 个颜色需补货</small></span>',
                total,
                total_capacity,
                low_count,
            )
        return format_html('<span class="stock-summary"><b>{} / {}g</b><small>耗材余量 / 总净重</small></span>', total, total_capacity)

    @admin.display(description="颜色数")
    def color_count_display(self, obj):
        return len(list(obj.color_inventories.all()))

    @admin.display(description="总盘数")
    def spool_count_display(self, obj):
        return sum(item.spool_count for item in obj.color_inventories.all())

    @admin.display(description="单克差额（元/g）")
    def unit_margin_display(self, obj):
        margin = obj.material_price_per_g - obj.material_cost_per_g
        css_class = "margin-positive" if margin >= 0 else "margin-negative"
        return format_html('<b class="{}">{}</b>', css_class, margin)

    def has_add_permission(self, request):
        return has_business_perm(request.user, "add_material")

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_material")

    def has_change_permission(self, request, obj=None):
        return has_business_perm(request.user, "change_material") or has_business_perm(
            request.user, "deactivate_material"
        )

    def has_delete_permission(self, request, obj=None):
        return False

    def get_list_display(self, request):
        fields = list(super().get_list_display(request))
        if not has_business_perm(request.user, "view_material_cost"):
            fields = [name for name in fields if name not in ("material_cost_per_g", "unit_margin_display")]
        if not has_business_perm(request.user, "view_quote"):
            fields = [name for name in fields if name != "material_price_per_g"]
        return fields

    def get_fieldsets(self, request, obj=None):
        fields = [("name", "is_active")]
        pricing_fields = []
        if has_business_perm(request.user, "view_material_cost"):
            pricing_fields.append("material_cost_per_g")
        if has_business_perm(request.user, "view_quote"):
            pricing_fields.append("material_price_per_g")
        if pricing_fields:
            fields.append(tuple(pricing_fields))
        return (("耗材设置", {"fields": tuple(fields)}),)

    def get_readonly_fields(self, request, obj=None):
        readonly = set(self.readonly_fields)
        if obj and not has_business_perm(request.user, "change_material"):
            readonly.update(field.name for field in self.model._meta.fields)
        if not has_business_perm(request.user, "view_material_cost"):
            readonly.add("material_cost_per_g")
        if not has_business_perm(request.user, "deactivate_material"):
            readonly.add("is_active")
        return tuple(readonly)


class StockStatusFilter(admin.SimpleListFilter):
    title = "库存状态"
    parameter_name = "stock_status"

    def lookups(self, request, model_admin):
        return (("empty", "缺货"), ("low", "库存偏低"), ("ok", "库存充足"))

    def queryset(self, request, queryset):
        if self.value() == "empty":
            return queryset.filter(stock_grams=0)
        if self.value() == "low":
            return queryset.filter(stock_grams__gt=0, stock_grams__lte=F("low_stock_threshold_grams"))
        if self.value() == "ok":
            return queryset.filter(stock_grams__gt=F("low_stock_threshold_grams"))
        return queryset


@admin.register(ManagedColorInventory)
class ManagedColorInventoryAdmin(AuditModelAdminMixin, admin.ModelAdmin):
    form = ColorInventoryForm
    list_display = (
        "color_preview",
        "material",
        "color",
        "spool_count",
        "stock_grams",
        "full_spool_weight_grams",
        "total_capacity_display",
        "low_stock_threshold_grams",
        "stock_progress",
        "stock_status",
        "material_cost_display",
        "material_price_display",
        "is_active",
        "updated_at",
    )
    list_editable = ()
    list_filter = ("material", "is_active", StockStatusFilter)
    search_fields = ("material__name", "color")
    list_select_related = ("material",)
    list_per_page = 30
    readonly_fields = ("stock_progress",)
    fieldsets = (
        ("颜色信息", {"fields": ("material", "color", "color_hex", "spool_count", "is_active")}),
        (
            "净重与库存提醒",
            {
                "fields": (("stock_grams", "full_spool_weight_grams"), "stock_progress", "low_stock_threshold_grams"),
                "description": "总可用净重由耗材盘数 × 单盘净重自动计算；当前净重低于或等于提醒值时显示补货提示。",
            },
        ),
    )

    class Media:
        css = {"all": ("/static/admin/material_management.css?v=20260817-14",)}

    @admin.display(description="颜色")
    def color_preview(self, obj):
        return format_html('<span class="color-preview" style="background:{}" title="{}"></span>', obj.color_hex, obj.color)

    @admin.display(description="库存状态")
    def stock_status(self, obj):
        return stock_status_html(obj)

    @admin.display(description="耗材余量")
    def stock_progress(self, obj):
        return stock_progress_html(obj)

    @admin.display(description="总净重（克）")
    def total_capacity_display(self, obj):
        return obj.total_capacity_grams

    @admin.display(description="材质成本（元/g）")
    def material_cost_display(self, obj):
        return obj.material.material_cost_per_g

    @admin.display(description="材质计价（元/g）")
    def material_price_display(self, obj):
        return obj.material.material_price_per_g

    def has_add_permission(self, request):
        return has_business_perm(request.user, "manage_material_color")

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_inventory")

    def has_change_permission(self, request, obj=None):
        return any(
            has_business_perm(request.user, code)
            for code in ("manage_material_color", "adjust_inventory", "change_stock_threshold")
        )

    def has_delete_permission(self, request, obj=None):
        return False

    def get_list_display(self, request):
        fields = list(super().get_list_display(request))
        if not has_business_perm(request.user, "view_material_cost"):
            fields = [name for name in fields if name != "material_cost_display"]
        if not has_business_perm(request.user, "view_quote"):
            fields = [name for name in fields if name != "material_price_display"]
        return fields

    def get_readonly_fields(self, request, obj=None):
        readonly = set(self.readonly_fields)
        if not has_business_perm(request.user, "manage_material_color"):
            readonly.update(("material", "color", "color_hex", "spool_count", "is_active"))
        if not has_business_perm(request.user, "adjust_inventory"):
            readonly.update(("stock_grams", "full_spool_weight_grams", "spool_count"))
        if not has_business_perm(request.user, "change_stock_threshold"):
            readonly.add("low_stock_threshold_grams")
        return tuple(readonly)
