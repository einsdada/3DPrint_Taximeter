from django.contrib import admin
from accounts.audit import AuditModelAdminMixin
from accounts.permissions import has_business_perm
from .models import ManagedPricingRule

@admin.register(ManagedPricingRule)
class ManagedPricingRuleAdmin(AuditModelAdminMixin, admin.ModelAdmin):
    list_display = ("name", "rule_scope", "average_power_w", "profit_margin_percent", "minimum_charge", "is_active", "updated_at")
    list_filter = ("is_default", "is_active", "material")
    search_fields = ("name", "material__name")
    list_select_related = ("material",)
    fieldsets = (
        ("适用范围", {"fields": ("name", "is_default", "material", "is_active")}),
        ("电费参数", {"fields": ("average_power_w", "electricity_cost_per_wh", "electricity_price_per_wh")}),
        ("机器折旧", {"fields": ("depreciation_cost_per_hour", "depreciation_price_per_hour")}),
        ("经营规则", {"fields": ("profit_margin_percent", "service_fee_per_spool", "rush_fee_percent", "minimum_charge")}),
    )
    @admin.display(description="适用范围")
    def rule_scope(self, obj): return "通用" if obj.is_default else (obj.material.name if obj.material else "未指定")

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "view_pricing_rule")

    def has_add_permission(self, request):
        return has_business_perm(request.user, "add_pricing_rule")

    def has_change_permission(self, request, obj=None):
        return has_business_perm(request.user, "change_pricing_rule") or has_business_perm(
            request.user, "toggle_pricing_rule"
        )

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj is None and has_business_perm(request.user, "add_pricing_rule"):
            return ()
        if has_business_perm(request.user, "change_pricing_rule"):
            return ()
        return tuple(
            field.name for field in self.model._meta.fields if field.name != "is_active"
        ) if has_business_perm(request.user, "toggle_pricing_rule") else tuple(
            field.name for field in self.model._meta.fields
        )
