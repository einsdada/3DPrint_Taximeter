from taximeter.models import OrderAttachment, PrintOrder


class OrderOverview(PrintOrder):
    class Meta:
        proxy = True
        verbose_name = "订单总览"
        verbose_name_plural = "订单总览"


class OrderAnalytics(PrintOrder):
    class Meta:
        proxy = True
        verbose_name = "经营统计"
        verbose_name_plural = "经营统计"


class ManagedOrder(PrintOrder):
    class Meta:
        proxy = True
        verbose_name = "订单列表"
        verbose_name_plural = "订单列表"


class ManagedAttachment(OrderAttachment):
    class Meta:
        proxy = True
        verbose_name = "订单附件"
        verbose_name_plural = "订单附件"


class RecycledOrder(PrintOrder):
    class Meta:
        proxy = True
        verbose_name = "订单回收站"
        verbose_name_plural = "订单回收站"
