from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from django.urls import reverse

from taximeter.models import Material, MaterialColorInventory, PrintOrder

from .admin import (
    ManagedOrderAdmin,
    PrintDurationField,
    PrintDurationWidget,
    RecycledOrderAdmin,
)
from .models import ManagedOrder, RecycledOrder


class PrintDurationFieldTests(SimpleTestCase):
    def test_hours_and_minutes_are_converted_to_decimal_hours(self):
        field = PrintDurationField()

        self.assertEqual(field.clean(["6", "30"]), Decimal("6.50"))

    def test_decimal_hours_are_split_for_editing(self):
        widget = PrintDurationWidget()

        self.assertEqual(widget.decompress(Decimal("2.25")), [2, 15])

    def test_minutes_must_be_less_than_one_hour(self):
        field = PrintDurationField()

        with self.assertRaises(ValidationError):
            field.clean(["1", "60"])


class OrderSectionQuerysetTests(TestCase):
    def test_active_orders_and_recycled_orders_are_separated(self):
        material = Material.objects.create(name="TEST-MATERIAL")
        active_order = PrintOrder.objects.create(
            order_number="TEST-ACTIVE",
            material=material,
            color="白色",
            print_hours=Decimal("1.00"),
            material_grams=Decimal("10.00"),
        )
        recycled_order = PrintOrder.objects.create(
            order_number="TEST-RECYCLED",
            material=material,
            color="黑色",
            print_hours=Decimal("2.00"),
            material_grams=Decimal("20.00"),
            deleted_at=timezone.now(),
        )

        active_ids = set(
            ManagedOrderAdmin(ManagedOrder, admin.site).get_queryset(None).values_list("pk", flat=True)
        )
        recycled_ids = set(
            RecycledOrderAdmin(RecycledOrder, admin.site).get_queryset(None).values_list("pk", flat=True)
        )

        self.assertEqual(active_ids, {active_order.pk})
        self.assertEqual(recycled_ids, {recycled_order.pk})

    def test_recycled_order_page_renders_when_deleted_orders_exist(self):
        user = get_user_model().objects.create_superuser(
            username="recycle-admin",
            email="recycle@example.com",
            password="test-password",
        )
        self.client.force_login(user)
        material = Material.objects.create(name="RECYCLE-PAGE-MATERIAL")
        PrintOrder.objects.create(
            order_number="TEST-RECYCLE-PAGE",
            material=material,
            color="黑色",
            print_hours=Decimal("2.00"),
            material_grams=Decimal("20.00"),
            deleted_at=timezone.now(),
        )

        response = self.client.get(
            reverse("admin:order_management_recycledorder_changelist")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "TEST-RECYCLE-PAGE")
        self.assertContains(response, "已删除")


class OrderConfirmationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="order-admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)
        self.material = Material.objects.create(name="CONFIRM-TEST-MATERIAL")
        self.order = PrintOrder.objects.create(
            order_number="TEST-CONFIRM",
            material=self.material,
            color="白色",
            print_hours=Decimal("1.50"),
            material_grams=Decimal("20.00"),
        )
        self.url = reverse("admin:order_management_managedorder_confirm", args=[self.order.pk])

    def test_confirmation_page_requires_explicit_post(self):
        response = self.client.get(self.url)
        self.order.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.order.status, PrintOrder.Status.PENDING)

    def test_order_detail_uses_operation_history_without_workflow(self):
        response = self.client.get(
            reverse("admin:order_management_managedorder_change", args=[self.order.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "操作记录")
        self.assertContains(response, "操作内容")
        self.assertContains(response, "操作人 / 来源")
        self.assertContains(response, "日期")
        self.assertContains(response, "创建订单")
        self.assertContains(response, "时间")
        self.assertNotContains(response, "订单流程")
        self.assertContains(response, "订单详情")
        self.assertNotContains(response, "ORDER DETAIL")

    def test_order_overview_focuses_on_queue_and_next_action(self):
        response = self.client.get(reverse("admin:order_management_orderoverview_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "经营统计")
        self.assertContains(response, "进入订单列表")
        self.assertContains(response, "当前需要关注")
        self.assertContains(response, "最近订单")
        self.assertContains(response, "确认订单")
        self.assertContains(response, "待办提醒")
        self.assertNotContains(response, "ORDER LIFECYCLE")

    def test_order_overview_month_summary_counts_completed_orders(self):
        self.order.status = PrintOrder.Status.COMPLETED
        self.order.completed_at = timezone.now()
        self.order.estimated_price = Decimal("100.00")
        self.order.save(
            update_fields=["status", "completed_at", "estimated_price", "updated_at"]
        )

        response = self.client.get(reverse("admin:order_management_orderoverview_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["month_completed_count"], 1)
        self.assertEqual(response.context["month_revenue"], Decimal("100.00"))

    def test_order_list_has_clear_heading_and_status_summary(self):
        response = self.client.get(
            reverse("admin:order_management_managedorder_changelist")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "订单处理中心")
        self.assertContains(response, "订单列表")
        self.assertContains(response, "待确认")
        self.assertContains(response, "待打印")
        self.assertContains(response, "打印中")
        self.assertContains(response, "已完成")
        self.assertEqual(response.context["order_summary"]["total"], 1)
        self.assertEqual(response.context["order_summary"]["pending"], 1)

    def test_admin_home_is_a_business_workbench(self):
        MaterialColorInventory.objects.create(
            material=self.material,
            color="测试白",
            stock_grams=Decimal("80.00"),
            low_stock_threshold_grams=Decimal("100.00"),
        )

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "今日工作台")
        self.assertContains(response, "当前待办")
        self.assertContains(response, "生产状态")
        self.assertContains(response, "本月经营摘要")
        self.assertContains(response, "库存预警")
        self.assertContains(response, "TEST-CONFIRM")
        self.assertContains(response, "fas fa-gauge-high")
        self.assertContains(response, "fas fa-list-check")

    def test_order_detail_renders_readable_pricing_formula(self):
        self.order.estimated_price = Decimal("23.68")
        self.order.actual_cost = Decimal("8.50")
        self.order.calculation_detail = {
            "material_charge": "4.00",
            "electricity_charge": "0.50",
            "depreciation_charge": "10.00",
            "service_fee": "4.00",
            "base_amount": "18.50",
            "pricing_rule": "测试计价规则",
            "profit_margin_percent": "28.00",
            "minimum_charge": "15.00",
            "actual_cost": "8.50",
            "total": "23.68",
        }
        self.order.save(update_fields=["estimated_price", "actual_cost", "calculation_detail", "updated_at"])

        response = self.client.get(
            reverse("admin:order_management_managedorder_change", args=[self.order.pk])
        )

        self.assertContains(response, "真实基础成本")
        self.assertContains(response, "计价成本")
        self.assertContains(response, "附加费用")
        self.assertContains(response, "最终报价")
        self.assertContains(response, "kW")
        self.assertContains(response, "元/度")
        self.assertContains(response, "max(报价小计")
        self.assertContains(response, "保底利润 ¥ 5.18")
        self.assertContains(response, "最大可能利润 ¥ 15.18")
        self.assertContains(response, "利润率 28%")
        self.assertContains(response, "¥ 15.18")
        self.assertContains(response, "测试计价规则")
        self.assertNotContains(response, '"material_charge"')
        self.assertNotContains(response, "<h2>金额</h2>", html=True)

    def test_post_confirms_pending_order(self):
        response = self.client.post(self.url)
        self.order.refresh_from_db()

        self.assertRedirects(
            response,
            reverse("admin:order_management_managedorder_changelist"),
        )
        self.assertEqual(self.order.status, PrintOrder.Status.CONFIRMED)

    def test_order_progresses_through_each_printing_stage(self):
        self.client.post(self.url)
        self.client.post(
            reverse("admin:order_management_managedorder_start", args=[self.order.pk])
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, PrintOrder.Status.PRINTING)

        self.client.post(
            reverse("admin:order_management_managedorder_complete", args=[self.order.pk])
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, PrintOrder.Status.COMPLETED)
        self.assertIsNotNone(self.order.completed_at)

    def test_analytics_settles_completed_orders_with_clear_profit_metrics(self):
        self.order.status = PrintOrder.Status.COMPLETED
        self.order.completed_at = timezone.now()
        self.order.estimated_price = Decimal("100.00")
        self.order.actual_cost = Decimal("40.00")
        self.order.calculation_detail = {"base_amount": "70.00"}
        self.order.save(
            update_fields=[
                "status",
                "completed_at",
                "estimated_price",
                "actual_cost",
                "calculation_detail",
                "updated_at",
            ]
        )

        response = self.client.get(
            reverse("admin:order_management_orderanalytics_changelist")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "经营统计")
        self.assertContains(response, "结算收入")
        self.assertContains(response, "真实成本")
        self.assertContains(response, "保底利润")
        self.assertContains(response, "最大可能利润")
        self.assertContains(response, "今天")
        self.assertContains(response, "本周")
        self.assertContains(response, "本月")
        self.assertContains(response, "本年")
        self.assertContains(response, "近3天")
        self.assertContains(response, "近5天")
        self.assertContains(response, "近7天")
        self.assertContains(response, "近15天")
        self.assertContains(response, "近30天")
        self.assertEqual(response.context["active_period"], "month")
        self.assertContains(response, "收入趋势")
        self.assertContains(response, "耗材贡献")
        self.assertContains(response, "颜色贡献")
        self.assertContains(response, "白色")
        self.assertContains(response, "100.00")
        self.assertContains(response, "40.00")
        self.assertContains(response, "30.00")
        self.assertContains(response, "60.00")

        custom_days_response = self.client.get(
            reverse("admin:order_management_orderanalytics_changelist"),
            {"days": "7"},
        )
        self.assertEqual(custom_days_response.status_code, 200)
        self.assertEqual(custom_days_response.context["selected_days"], 7)
        self.assertEqual(custom_days_response.context["active_period"], "days")
        self.assertContains(custom_days_response, 'class="analytics-days-filter is-active"')
        self.assertContains(custom_days_response, '<option value="7" selected>近7天</option>', html=True)
        self.assertEqual(
            (custom_days_response.context["end_date"] - custom_days_response.context["start_date"]).days,
            6,
        )

    def test_pending_order_cannot_skip_directly_to_completed(self):
        self.client.post(
            reverse("admin:order_management_managedorder_complete", args=[self.order.pk])
        )
        self.order.refresh_from_db()

        self.assertEqual(self.order.status, PrintOrder.Status.PENDING)
