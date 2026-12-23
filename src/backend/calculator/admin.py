from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse

from accounts.permissions import has_business_perm
from taximeter.models import Material
from taximeter.serializers import calculate_quote
from .models import PricingCalculator


@admin.register(PricingCalculator)
class PricingCalculatorAdmin(admin.ModelAdmin):
    def changelist_view(self, request, extra_context=None):
        if not has_business_perm(request.user, "use_calculator"):
            raise PermissionDenied
        result = error = None
        if request.method == "POST":
            try:
                material = Material.objects.get(pk=request.POST.get("material"), is_active=True)
                total, _, _ = calculate_quote(material, request.POST.get("hours"), request.POST.get("grams"), request.POST.get("spools"))
                result = {"total": total, "material": material.name, "color": request.POST.get("color"), "hours": request.POST.get("hours"), "grams": request.POST.get("grams"), "spools": request.POST.get("spools"), "notes": request.POST.get("notes")}
            except Exception as exc:
                error = str(exc)
        context = {**self.admin_site.each_context(request), "title": "计价器", "materials": Material.objects.filter(is_active=True).prefetch_related("color_inventories"), "result": result, "error": error}
        return TemplateResponse(request, "admin/pricing_calculator.html", context)

    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False

    def has_view_permission(self, request, obj=None):
        return has_business_perm(request.user, "use_calculator")

    def has_change_permission(self, request, obj=None):
        return has_business_perm(request.user, "use_calculator")
