"""Application service for calculating a quote."""

from ..domain.pricing import PriceCalculator, QuoteResult


class QuoteService:
    def __init__(self, calculator: PriceCalculator | None = None):
        self.calculator = calculator or PriceCalculator()

    def quote(self, order: dict[str, float], profile: dict[str, float], expedited: bool) -> QuoteResult:
        return self.calculator.calculate(order, profile, expedited)
