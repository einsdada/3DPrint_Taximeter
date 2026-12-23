from decimal import Decimal

from django.contrib.auth import authenticate
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from order_management.models import ManagedOrder
from taximeter.models import Material, PrintOrder

from .forms import BusinessGroupForm
from .models import AuditEvent, User
from .permissions import BUSINESS_PERMISSION_CODES


class DefaultAdminTests(TestCase):
    def test_default_admin_is_seeded_with_expected_credentials(self):
        admin = User.objects.get(username="admin")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_active)
        self.assertEqual(admin.account_type, User.AccountType.STAFF)
        self.assertNotEqual(admin.password, "admin")
        self.assertTrue(admin.check_password("admin"))
        self.assertEqual(authenticate(username="admin", password="admin"), admin)


class PersonnelManagementPermissionTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="root-admin", email="root@example.com", password="test-password"
        )
        self.staff = User.objects.create_user(
            username="business-staff", email="staff@example.com", password="test-password", is_staff=True
        )

    def test_only_superuser_can_open_people_and_group_management(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_changelist")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:auth_group_changelist")).status_code, 403)

        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:auth_group_changelist")).status_code, 200)

    def test_group_form_only_offers_business_permissions(self):
        offered = set(BusinessGroupForm().fields["permissions"].queryset.values_list("codename", flat=True))
        self.assertEqual(offered, BUSINESS_PERMISSION_CODES)
        self.assertNotIn("change_user", offered)
        self.assertNotIn("change_group", offered)

    def test_customer_cannot_be_staff_or_join_internal_group(self):
        customer = User(
            username="customer", account_type=User.AccountType.CUSTOMER, is_staff=True
        )
        with self.assertRaises(ValidationError):
            customer.full_clean()


class BusinessPermissionTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="order-staff", email="order@example.com", password="test-password", is_staff=True
        )
        self.group = Group.objects.create(name="自定义业务组")
        self.staff.groups.add(self.group)
        self.material = Material.objects.create(name="AUTH-MATERIAL")
        self.order = PrintOrder.objects.create(
            order_number="AUTH-ORDER",
            material=self.material,
            color="白色",
            print_hours=Decimal("1.00"),
            material_grams=Decimal("10.00"),
            estimated_price=Decimal("30.00"),
            actual_cost=Decimal("10.00"),
        )
        self.client.force_login(self.staff)

    def grant(self, *codenames):
        permissions = Permission.objects.filter(
            content_type__app_label="accounts", codename__in=codenames
        )
        self.group.permissions.add(*permissions)
        self.staff = User.objects.get(pk=self.staff.pk)

    def test_group_permissions_control_business_pages_and_finance(self):
        self.grant("view_order", "view_quote")
        self.assertEqual(
            self.client.get(reverse("admin:order_management_managedorder_changelist")).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("admin:order_management_orderanalytics_changelist")).status_code,
            403,
        )
        dashboard = self.client.get(reverse("admin:index"))
        self.assertNotContains(dashboard, "本月经营摘要")

    def test_trash_requires_permission_and_get_never_mutates(self):
        url = reverse("admin:order_management_managedorder_trash", args=[self.order.pk])
        self.grant("view_order")
        self.assertEqual(self.client.get(url).status_code, 403)

        self.grant("trash_order")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.order.refresh_from_db()
        self.assertIsNone(self.order.deleted_at)

        self.assertEqual(self.client.post(url).status_code, 302)
        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.deleted_at)
        self.assertTrue(AuditEvent.objects.filter(target_id=str(self.order.pk), action="移入回收站").exists())

    def test_quote_does_not_imply_profit_visibility(self):
        self.grant("view_order", "view_quote")
        response = self.client.get(reverse("admin:order_management_managedorder_changelist"))
        self.assertContains(response, "30.00")
        self.assertNotContains(response, "20.00")

    def test_financial_export_has_independent_permission(self):
        url = reverse("admin:order_management_orderanalytics_export")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.grant("export_financial_data")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")

    def test_create_order_permission_can_create_without_change_permission(self):
        self.grant("create_order")
        response = self.client.post(
            reverse("admin:order_management_managedorder_add"),
            {
                "customer_name": "测试客户",
                "material": self.material.pk,
                "color": "白色",
                "print_hours_0": "1",
                "print_hours_1": "30",
                "material_grams": "12",
                "spool_count": "1",
                "notes": "后台代客创建",
                "_save": "保存",
            },
        )
        self.assertEqual(response.status_code, 302)
        created = PrintOrder.objects.exclude(pk=self.order.pk).get()
        self.assertEqual(created.created_by_id, self.staff.pk)
        self.assertEqual(created.status, PrintOrder.Status.PENDING)
