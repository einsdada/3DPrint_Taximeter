from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from .permissions import BUSINESS_PERMISSIONS


class User(AbstractUser):
    class AccountType(models.TextChoices):
        STAFF = "staff", "内部员工"
        CUSTOMER = "customer", "客户"
        SYSTEM = "system", "系统账号"

    email = models.EmailField("邮箱", unique=True, null=True, blank=True)
    display_name = models.CharField("显示名称", max_length=80, blank=True)
    phone = models.CharField("手机号", max_length=32, null=True, blank=True, unique=True)
    account_type = models.CharField(
        "账号类型", max_length=16, choices=AccountType.choices, default=AccountType.STAFF
    )
    must_change_password = models.BooleanField("下次登录必须修改密码", default=False)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta(AbstractUser.Meta):
        verbose_name = "人员账号"
        verbose_name_plural = "人员账号"
        permissions = BUSINESS_PERMISSIONS

    def __str__(self):
        return self.display_name or self.get_full_name() or self.username

    def clean(self):
        super().clean()
        if self.account_type == self.AccountType.CUSTOMER and (self.is_staff or self.is_superuser):
            raise ValidationError("客户账号不能进入管理后台或成为超级管理员。")


class AuditEvent(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="操作人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    actor_label = models.CharField("操作人快照", max_length=150, blank=True)
    action = models.CharField("操作", max_length=80)
    target_model = models.CharField("对象类型", max_length=120)
    target_id = models.CharField("对象 ID", max_length=64, blank=True)
    target_label = models.CharField("对象名称", max_length=255, blank=True)
    changes = models.JSONField("变更内容", default=dict, blank=True)
    ip_address = models.GenericIPAddressField("IP 地址", null=True, blank=True)
    user_agent = models.CharField("用户代理", max_length=500, blank=True)
    created_at = models.DateTimeField("操作时间", auto_now_add=True)

    class Meta:
        verbose_name = "业务操作记录"
        verbose_name_plural = "业务操作记录"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("target_model", "target_id", "-created_at"))]
        default_permissions = ("view",)

    def __str__(self):
        return f"{self.actor_label or '系统'} · {self.action} · {self.target_label}"
