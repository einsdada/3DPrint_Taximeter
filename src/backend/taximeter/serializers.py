import secrets
from decimal import Decimal, ROUND_HALF_UP
from pathlib import PurePath

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from accounts.permissions import has_business_perm
from .models import Material, OrderAttachment, PricingRule, PrintOrder


MONEY = Decimal("0.01")


def calculate_quote(material, print_hours, material_grams, spool_count):
    rule = PricingRule.for_material(material)
    if not rule:
        raise serializers.ValidationError("尚未配置可用的通用计价规则。")
    hours = Decimal(print_hours)
    grams = Decimal(material_grams)
    spools = Decimal(spool_count)

    material_charge = grams * material.material_price_per_g
    electricity_charge = hours * rule.average_power_w * rule.electricity_price_per_wh
    depreciation_charge = hours * rule.depreciation_price_per_hour
    service_fee = spools * rule.service_fee_per_spool
    base_amount = material_charge + electricity_charge + depreciation_charge + service_fee
    amount_with_profit = base_amount * (Decimal("1") + rule.profit_margin_percent / Decimal("100"))
    total = max(rule.minimum_charge, amount_with_profit).quantize(MONEY, rounding=ROUND_HALF_UP)

    material_cost = grams * material.material_cost_per_g
    electricity_cost = hours * rule.average_power_w * rule.electricity_cost_per_wh
    depreciation_cost = hours * rule.depreciation_cost_per_hour
    actual_cost = (material_cost + electricity_cost + depreciation_cost).quantize(
        MONEY, rounding=ROUND_HALF_UP
    )

    detail = {
        "material_charge": str(material_charge.quantize(MONEY, rounding=ROUND_HALF_UP)),
        "electricity_charge": str(electricity_charge.quantize(MONEY, rounding=ROUND_HALF_UP)),
        "depreciation_charge": str(depreciation_charge.quantize(MONEY, rounding=ROUND_HALF_UP)),
        "service_fee": str(service_fee.quantize(MONEY, rounding=ROUND_HALF_UP)),
        "base_amount": str(base_amount.quantize(MONEY, rounding=ROUND_HALF_UP)),
        "pricing_rule": rule.name,
        "material_cost_per_g": str(material.material_cost_per_g),
        "material_price_per_g": str(material.material_price_per_g),
        "average_power_w": str(rule.average_power_w),
        "electricity_cost_per_wh": str(rule.electricity_cost_per_wh),
        "electricity_price_per_wh": str(rule.electricity_price_per_wh),
        "depreciation_cost_per_hour": str(rule.depreciation_cost_per_hour),
        "depreciation_price_per_hour": str(rule.depreciation_price_per_hour),
        "service_fee_per_spool": str(rule.service_fee_per_spool),
        "profit_margin_percent": str(rule.profit_margin_percent),
        "minimum_charge": str(rule.minimum_charge),
        "actual_cost": str(actual_cost),
        "total": str(total),
    }
    return total, actual_cost, detail


def generate_order_number():
    prefix = timezone.localtime().strftime("3DP-%y%m%d")
    while True:
        number = f"{prefix}-{secrets.randbelow(9000) + 1000}"
        if not PrintOrder.objects.filter(order_number=number).exists():
            return number


class MaterialSerializer(serializers.ModelSerializer):
    colors = serializers.SerializerMethodField()

    def get_colors(self, obj):
        prefetched = getattr(obj, "active_colors", None)
        if prefetched is not None:
            return [item.color for item in prefetched]
        return list(obj.color_inventories.filter(is_active=True).values_list("color", flat=True))

    class Meta:
        model = Material
        fields = ["id", "name", "colors"]


class QuoteRequestSerializer(serializers.Serializer):
    material_id = serializers.PrimaryKeyRelatedField(
        source="material", queryset=Material.objects.filter(is_active=True)
    )
    color = serializers.CharField(max_length=50)
    print_hours = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    material_grams = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    spool_count = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        material = attrs["material"]
        available_colors = set(
            material.color_inventories.filter(is_active=True).values_list("color", flat=True)
        )
        if available_colors and attrs["color"] not in available_colors:
            raise serializers.ValidationError({"color": "所选颜色不属于该耗材。"})
        return attrs

    def quote(self):
        data = self.validated_data
        total, _, _ = calculate_quote(
            data["material"], data["print_hours"], data["material_grams"], data["spool_count"]
        )
        return {"quoted_at": timezone.localtime(), "total": total}


class PrintOrderCreateSerializer(QuoteRequestSerializer):
    customer_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    model_file = serializers.FileField(required=False, write_only=True)
    reference_image = serializers.ImageField(required=False, write_only=True)

    def validate_model_file(self, value):
        if value.size > 50 * 1024 * 1024:
            raise serializers.ValidationError("模型文件不能超过 50 MB。")
        if PurePath(value.name).suffix.lower() not in {".stl", ".obj", ".3mf", ".step", ".stp"}:
            raise serializers.ValidationError("仅支持 STL、OBJ、3MF、STEP 或 STP 模型文件。")
        return value

    def validate_reference_image(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("参考图片不能超过 10 MB。")
        return value

    @transaction.atomic
    def create(self, validated_data):
        model_file = validated_data.pop("model_file", None)
        reference_image = validated_data.pop("reference_image", None)
        material = validated_data.pop("material")
        total, actual_cost, detail = calculate_quote(
            material,
            validated_data["print_hours"],
            validated_data["material_grams"],
            validated_data["spool_count"],
        )
        request = self.context.get("request")
        order = PrintOrder.objects.create(
            order_number=generate_order_number(),
            material=material,
            estimated_price=total,
            actual_cost=actual_cost,
            calculation_detail=detail,
            created_by=request.user if request and request.user.is_authenticated else None,
            **validated_data,
        )
        for kind, file in (
            (OrderAttachment.Kind.MODEL, model_file),
            (OrderAttachment.Kind.IMAGE, reference_image),
        ):
            if file:
                OrderAttachment.objects.create(
                    order=order, kind=kind, file=file, original_name=file.name
                )
        return order

    def to_representation(self, instance):
        return PrintOrderSerializer(instance, context=self.context).data


class OrderAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderAttachment
        fields = ["id", "kind", "original_name", "uploaded_at"]


class PrintOrderSerializer(serializers.ModelSerializer):
    material_name = serializers.CharField(source="material.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    attachments = OrderAttachmentSerializer(many=True, read_only=True)
    profit = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    is_deleted = serializers.BooleanField(read_only=True)

    class Meta:
        model = PrintOrder
        fields = [
            "id", "order_number", "customer_name", "material", "material_name", "color",
            "print_hours", "material_grams", "spool_count", "notes", "estimated_price",
            "actual_cost", "profit", "calculation_detail", "status", "status_display",
            "attachments", "is_deleted", "deleted_at", "created_at", "updated_at",
        ]
        read_only_fields = [
            "order_number", "estimated_price", "actual_cost", "profit", "calculation_detail",
            "deleted_at", "created_at", "updated_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not has_business_perm(user, "view_actual_cost"):
            data.pop("actual_cost", None)
        if not user or not has_business_perm(user, "view_order_profit"):
            data.pop("profit", None)
        if not user or not has_business_perm(user, "view_calculation_detail"):
            data.pop("calculation_detail", None)
        return data
