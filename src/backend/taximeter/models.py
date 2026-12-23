from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone


class Material(models.Model):
    """可用于打印计价的耗材。"""

    name = models.CharField("耗材名称", max_length=50, unique=True)
    is_active = models.BooleanField("启用", default=True)
    material_cost_per_g = models.DecimalField("耗材成本（元/g）", max_digits=10, decimal_places=4, default=0)
    material_price_per_g = models.DecimalField("耗材计价（元/g）", max_digits=10, decimal_places=4, default=0)
    display_order = models.PositiveIntegerField("显示顺序", default=0, help_text="数字越小，在耗材总览中越靠前。")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "material_management_material"
        verbose_name = "耗材"
        verbose_name_plural = "耗材"
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name


class MaterialColorInventory(models.Model):
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="color_inventories", verbose_name="耗材")
    color = models.CharField("颜色", max_length=50)
    color_hex = models.CharField(
        "显示颜色",
        max_length=7,
        default="#808080",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "请输入 #RRGGBB 格式的颜色值。")],
        help_text="用于后台色块预览，不影响颜色名称。",
    )
    stock_grams = models.DecimalField("当前净重（剩余量，克）", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(Decimal("0"))])
    spool_count = models.PositiveIntegerField("耗材盘数", default=1, validators=[MinValueValidator(1)])
    full_spool_weight_grams = models.DecimalField(
        "单盘净重（满盘量，克）",
        max_digits=12,
        decimal_places=2,
        default=1000,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    low_stock_threshold_grams = models.DecimalField("低库存提醒（克）", max_digits=12, decimal_places=2, default=100)
    is_active = models.BooleanField("可选", default=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "material_management_color_inventory"
        verbose_name = "颜色库存"
        verbose_name_plural = "颜色库存"
        constraints = [models.UniqueConstraint(fields=["material", "color"], name="unique_material_color")]
        ordering = ["material", "color"]

    def __str__(self):
        return f"{self.material.name} · {self.color}"

    def clean(self):
        super().clean()
        if (
            self.stock_grams is not None
            and self.full_spool_weight_grams is not None
            and self.stock_grams > self.total_capacity_grams
        ):
            raise ValidationError({"stock_grams": "当前净重不能大于盘数对应的总净重。"})

    @property
    def total_capacity_grams(self):
        if not self.full_spool_weight_grams or not self.spool_count:
            return Decimal("0")
        return self.full_spool_weight_grams * self.spool_count

    @property
    def stock_percent(self):
        if self.total_capacity_grams <= 0:
            return 0
        return min(100, max(0, round(float(self.stock_grams / self.total_capacity_grams * 100))))


class PricingRule(models.Model):
    name = models.CharField("规则名称", max_length=100)
    material = models.OneToOneField(Material, on_delete=models.CASCADE, related_name="pricing_override", verbose_name="指定耗材", null=True, blank=True)
    is_default = models.BooleanField("通用规则", default=False)
    is_active = models.BooleanField("启用", default=True)
    average_power_w = models.DecimalField("平均功率（W）", max_digits=10, decimal_places=2, default=120)
    electricity_cost_per_wh = models.DecimalField("电费成本（元/Wh）", max_digits=10, decimal_places=6, default=0)
    electricity_price_per_wh = models.DecimalField("电费计价（元/Wh）", max_digits=10, decimal_places=6, default=0)
    depreciation_cost_per_hour = models.DecimalField("机器折旧成本（元/h）", max_digits=10, decimal_places=4, default=0)
    depreciation_price_per_hour = models.DecimalField("机器折旧计价（元/h）", max_digits=10, decimal_places=4, default=0)
    profit_margin_percent = models.DecimalField("利润率（%）", max_digits=6, decimal_places=2, default=0, validators=[MinValueValidator(Decimal("0"))])
    service_fee_per_spool = models.DecimalField("每盘服务费（元）", max_digits=10, decimal_places=2, default=0)
    rush_fee_percent = models.DecimalField("加急费率（%）", max_digits=6, decimal_places=2, default=0)
    minimum_charge = models.DecimalField("最低消费价格（元）", max_digits=10, decimal_places=2, default=0)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "pricing_rule"
        verbose_name = "计价规则"
        verbose_name_plural = "计价规则"
        ordering = ["-is_default", "name"]

    def __str__(self):
        return self.name

    @classmethod
    def for_material(cls, material):
        return (
            cls.objects.filter(is_active=True)
            .filter(Q(material=material) | Q(is_default=True))
            .annotate(
                scope_priority=Case(
                    When(material=material, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .order_by("scope_priority", "name")
            .first()
        )
class PrintOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "待确认"
        CONFIRMED = "confirmed", "已确认"
        PRINTING = "printing", "打印中"
        COMPLETED = "completed", "已完成"
        CANCELLED = "cancelled", "已取消"

    order_number = models.CharField("订单号", max_length=32, unique=True)
    customer_name = models.CharField("客户名称", max_length=100, blank=True)
    material = models.ForeignKey(
        Material,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="耗材",
    )
    color = models.CharField("耗材颜色", max_length=50)
    print_hours = models.DecimalField(
        "打印时间（小时）",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    material_grams = models.DecimalField(
        "耗材用量（克）",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    spool_count = models.PositiveIntegerField("打印盘数", default=1)
    notes = models.TextField("备注", blank=True)
    estimated_price = models.DecimalField(
        "报价金额", max_digits=12, decimal_places=2, default=0
    )
    actual_cost = models.DecimalField(
        "实际成本", max_digits=12, decimal_places=2, default=0
    )
    calculation_detail = models.JSONField("计价过程", default=dict, blank=True)
    status = models.CharField(
        "订单状态", max_length=20, choices=Status.choices, default=Status.PENDING
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_print_orders",
        verbose_name="创建人",
    )
    deleted_at = models.DateTimeField("移入回收站时间", null=True, blank=True)
    completed_at = models.DateTimeField("完成时间", null=True, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "order_management_print_order"
        verbose_name = "打印订单"
        verbose_name_plural = "打印订单"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["deleted_at"]),
        ]

    def __str__(self):
        return self.order_number

    @property
    def profit(self):
        return self.estimated_price - self.actual_cost

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def move_to_trash(self):
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at", "updated_at"])


class OrderAttachment(models.Model):
    class Kind(models.TextChoices):
        MODEL = "model", "模型文件"
        IMAGE = "image", "参考截图"

    order = models.ForeignKey(
        PrintOrder,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="订单",
    )
    kind = models.CharField("附件类型", max_length=20, choices=Kind.choices)
    file = models.FileField("附件", upload_to="orders/%Y/%m/%d/")
    original_name = models.CharField("原始文件名", max_length=255, blank=True)
    uploaded_at = models.DateTimeField("上传时间", auto_now_add=True)

    class Meta:
        db_table = "order_management_order_attachment"
        verbose_name = "订单附件"
        verbose_name_plural = "订单附件"
        ordering = ["uploaded_at"]

    def __str__(self):
        return self.original_name or self.file.name
