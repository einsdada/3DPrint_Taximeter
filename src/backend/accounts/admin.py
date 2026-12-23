from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db.models import Count

from .audit import record_audit
from .forms import BusinessGroupForm, StaffUserChangeForm, StaffUserCreationForm
from .models import AuditEvent, User


class SuperuserOnlyAdminMixin:
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_active and request.user.is_superuser


@admin.register(User)
class StaffUserAdmin(SuperuserOnlyAdminMixin, UserAdmin):
    add_form = StaffUserCreationForm
    form = StaffUserChangeForm
    list_display = (
        "username", "display_name", "email", "account_type", "is_staff", "is_active", "group_names"
    )
    list_filter = ("account_type", "is_staff", "is_active", "groups")
    search_fields = ("username", "display_name", "email", "phone")
    readonly_fields = ("last_login", "date_joined", "updated_at")
    fieldsets = (
        ("账号", {"fields": ("username", "password")}),
        ("基本资料", {"fields": ("display_name", "first_name", "last_name", "email", "phone")}),
        ("账号状态", {"fields": ("account_type", "is_active", "is_staff", "is_superuser", "must_change_password")}),
        ("职能组", {"fields": ("groups",), "description": "业务权限仅通过职能组授予。"}),
        ("登录记录", {"fields": ("last_login", "date_joined", "updated_at")}),
    )
    add_fieldsets = (
        (
            "创建人员账号",
            {
                "classes": ("wide",),
                "fields": (
                    "username", "email", "display_name", "phone", "account_type",
                    "password1", "password2", "is_staff", "is_active", "must_change_password", "groups",
                ),
            },
        ),
    )
    filter_horizontal = ("groups",)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("groups")

    @admin.display(description="所属职能组")
    def group_names(self, obj):
        return "、".join(group.name for group in obj.groups.all()) or "-"

    def save_model(self, request, obj, form, change):
        if change:
            previous = User.objects.get(pk=obj.pk)
            removing_last_superuser = (
                previous.is_superuser
                and previous.is_active
                and (not obj.is_superuser or not obj.is_active)
                and User.objects.filter(is_superuser=True, is_active=True).count() <= 1
            )
            if removing_last_superuser:
                raise PermissionDenied("不能停用或降权最后一个有效超级管理员。")
        if change and obj.pk == request.user.pk and not obj.is_superuser:
            raise PermissionDenied("不能移除自己的超级管理员权限。")
        super().save_model(request, obj, form, change)
        record_audit(request, "修改人员账号" if change else "创建人员账号", obj)

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.unregister(Group)


@admin.register(Group)
class BusinessGroupAdmin(SuperuserOnlyAdminMixin, GroupAdmin):
    form = BusinessGroupForm
    list_display = ("name", "permission_count")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(permission_total=Count("permissions"))

    @admin.display(description="业务权限数")
    def permission_count(self, obj):
        return obj.permission_total

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record_audit(request, "修改职能组" if change else "创建职能组", obj)


@admin.register(AuditEvent)
class AuditEventAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "actor_label", "action", "target_model", "target_label", "ip_address")
    list_filter = ("action", "target_model", "created_at")
    search_fields = ("actor_label", "target_label", "target_id")
    readonly_fields = tuple(field.name for field in AuditEvent._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
