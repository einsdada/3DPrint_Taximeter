from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient, APITestCase

from .models import Material, MaterialColorInventory, OrderAttachment, PricingRule, PrintOrder


class DefaultMaterialSeedTests(TestCase):
    def test_only_pla_black_and_white_are_seeded(self):
        self.assertEqual(list(Material.objects.values_list("name", flat=True)), ["PLA"])
        colors = list(
            MaterialColorInventory.objects.filter(material__name="PLA")
            .order_by("color")
            .values_list("color", flat=True)
        )
        self.assertEqual(set(colors), {"曜石黑", "象牙白"})
        self.assertEqual(len(colors), 2)
        self.assertEqual(PricingRule.objects.filter(is_default=True, is_active=True).count(), 1)
        self.assertFalse(PricingRule.objects.filter(material__isnull=False).exists())


@override_settings(MEDIA_ROOT="test-media")
class PublicOrderApiTests(APITestCase):
    def setUp(self):
        self.material, _ = Material.objects.update_or_create(
            name="PLA", defaults={
            "is_active": True,
            "material_cost_per_g": Decimal("0.09"),
            "material_price_per_g": Decimal("0.18"),
            },
        )
        MaterialColorInventory.objects.update_or_create(material=self.material, color="曜石黑")
        PricingRule.objects.update_or_create(
            is_default=True, defaults={
            "name": "通用规则", "average_power_w": Decimal("120"),
            "electricity_cost_per_wh": Decimal("0.0006"),
            "depreciation_cost_per_hour": Decimal("1.8"),
            "electricity_price_per_wh": Decimal("0.0012"),
            "depreciation_price_per_hour": Decimal("3.2"),
            "profit_margin_percent": Decimal("28"),
            "minimum_charge": Decimal("15"),
            "service_fee_per_spool": Decimal("3"),
            }
        )

    def payload(self):
        return {
            "material_id": self.material.pk,
            "color": "曜石黑",
            "print_hours": "6",
            "material_grams": "120",
            "spool_count": 1,
        }

    def tearDown(self):
        for attachment in OrderAttachment.objects.all():
            attachment.file.delete(save=False)
        super().tearDown()

    def test_materials_and_quote_are_available_to_visitors(self):
        materials = self.client.get("/api/materials/")
        self.assertEqual(materials.status_code, 200)
        self.assertIn("PLA", [item["name"] for item in materials.data])

        quote = self.client.post("/api/quotes/calculate/", self.payload(), format="json")
        self.assertEqual(quote.status_code, 200)
        self.assertGreater(Decimal(quote.data["total"]), 0)
        self.assertNotIn("actual_cost", quote.data)
        self.assertNotIn("detail", quote.data)

    def test_order_and_model_attachment_are_saved(self):
        payload = self.payload()
        payload["notes"] = "表面需要精细处理"
        payload["model_file"] = SimpleUploadedFile(
            "sample.stl", b"solid sample\nendsolid sample", content_type="model/stl"
        )

        response = self.client.post("/api/orders/", payload, format="multipart")

        self.assertEqual(response.status_code, 201)
        self.assertNotIn("actual_cost", response.data)
        self.assertNotIn("profit", response.data)
        order = PrintOrder.objects.get(order_number=response.data["order_number"])
        self.assertEqual(order.notes, "表面需要精细处理")
        self.assertGreater(order.estimated_price, 0)
        self.assertEqual(Decimal(order.calculation_detail["average_power_w"]), Decimal("120"))
        self.assertEqual(Decimal(order.calculation_detail["material_price_per_g"]), Decimal("0.18"))
        self.assertEqual(Decimal(order.calculation_detail["profit_margin_percent"]), Decimal("28"))
        self.assertEqual(OrderAttachment.objects.filter(order=order).count(), 1)

    def test_order_submission_is_not_blocked_by_existing_admin_session(self):
        user = get_user_model().objects.create_user(
            username="logged-in-admin", password="test-password", is_staff=True
        )
        browser_client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(browser_client.login(username=user.username, password="test-password"))

        response = browser_client.post("/api/orders/", self.payload(), format="json")

        self.assertEqual(response.status_code, 201)

    def test_materials_list_query_count_does_not_grow_with_materials(self):
        for index in range(3):
            material = Material.objects.create(name=f"QUERY-MATERIAL-{index}")
            MaterialColorInventory.objects.create(material=material, color="测试色")

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/materials/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(queries), 2)

    def test_pricing_rule_lookup_uses_one_query(self):
        with CaptureQueriesContext(connection) as queries:
            rule = PricingRule.for_material(self.material)

        self.assertIsNotNone(rule)
        self.assertEqual(len(queries), 1)


class RemovedCustomManagementApiTests(APITestCase):
    def test_custom_management_endpoint_is_not_exposed(self):
        response = self.client.get("/api/admin/orders/")
        self.assertEqual(response.status_code, 404)

        response = self.client.post("/api/auth/login/", {}, format="json")
        self.assertEqual(response.status_code, 404)
