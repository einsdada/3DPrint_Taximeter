from taximeter.models import Material


class PricingCalculator(Material):
    class Meta:
        proxy = True
        verbose_name = "计价器"
        verbose_name_plural = "计价器"
