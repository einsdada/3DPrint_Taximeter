from taximeter.models import PricingRule

class ManagedPricingRule(PricingRule):
    class Meta:
        proxy = True
        verbose_name = "计价规则"
        verbose_name_plural = "计价规则"
