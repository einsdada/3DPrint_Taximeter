import json
from django.contrib.auth import get_user_model
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from taximeter.models import Material, MaterialColorInventory


class MaterialOverviewStatusTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="overview-admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)
        self.material = Material.objects.create(name="TEST", is_active=True)
        self.status_url = reverse("admin:material_management_materialoverview_status")

    def test_status_version_changes_after_material_is_updated(self):
        first_version = self.client.get(self.status_url).json()["version"]

        self.material.is_active = False
        self.material.save(update_fields=["is_active", "updated_at"])

        response = self.client.get(self.status_url)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotEqual(response.json()["version"], first_version)

    def test_overview_order_can_be_saved(self):
        second_material = Material.objects.create(name="SECOND", is_active=True)
        reorder_url = reverse("admin:material_management_materialoverview_reorder")
        remaining_ids = list(
            Material.objects.exclude(pk=second_material.pk).values_list("pk", flat=True)
        )
        response = self.client.post(
            reorder_url,
            data=json.dumps({"order": [second_material.pk, *remaining_ids]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.material.refresh_from_db()
        second_material.refresh_from_db()
        self.assertEqual(second_material.display_order, 1)
        self.assertEqual(self.material.display_order, remaining_ids.index(self.material.pk) + 2)

class MaterialColorInventoryWeightTests(TestCase):
    def setUp(self):
        self.material = Material.objects.create(name="PLA-TEST")

    def test_stock_percent_uses_full_spool_weight(self):
        inventory = MaterialColorInventory(
            material=self.material,
            color="白色",
            spool_count=3,
            stock_grams=Decimal("1500"),
            full_spool_weight_grams=Decimal("750"),
        )
        self.assertEqual(inventory.total_capacity_grams, Decimal("2250"))
        self.assertEqual(inventory.stock_percent, 67)

    def test_current_weight_cannot_exceed_full_spool_weight(self):
        inventory = MaterialColorInventory(
            material=self.material,
            color="黑色",
            spool_count=2,
            stock_grams=Decimal("2001"),
            full_spool_weight_grams=Decimal("1000"),
        )
        with self.assertRaises(ValidationError):
            inventory.full_clean()
