"""Regression tests for the default pricing parameters."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taximeter.domain.pricing import PriceCalculator
from taximeter.infrastructure.profile_repository import load_template_defaults

PROFILE_DEFAULTS = load_template_defaults(ROOT / "data" / "material_profiles.template.jsonc")


class PricingDefaultsTests(unittest.TestCase):
    def test_defaults_use_zero_profit_and_point_six_quote_electricity(self) -> None:
        for material in ("PLA", "PETG"):
            profile = PROFILE_DEFAULTS[material]
            self.assertEqual(profile["profit_rate"], "0")
            self.assertEqual(profile["quote_electricity"], "0.60")

    def test_template_matches_the_new_defaults(self) -> None:
        template = (ROOT / "data" / "material_profiles.template.jsonc").read_text(encoding="utf-8")
        stored = json.loads(re.sub(r"(?m)^\s*//.*$", "", template))
        for material in ("PLA", "PETG"):
            self.assertEqual(stored[material]["profit_rate"], "0")
            self.assertEqual(stored[material]["quote_electricity"], "0.60")
        self.assertEqual(PROFILE_DEFAULTS, stored)

    def test_zero_profit_rate_does_not_add_a_markup(self) -> None:
        profile = {key: float(value) for key, value in PROFILE_DEFAULTS["PLA"].items()}
        result = PriceCalculator().calculate(
            {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0},
            profile,
            False,
        )
        self.assertAlmostEqual(result.quote_base, 26.5)
        self.assertAlmostEqual(result.pricing_base, 28.5)
        self.assertAlmostEqual(result.final_price, result.pricing_base)


class ProfileValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.order = {"hours": 10.0, "weight": 100.0, "plates": 1.0, "other_fee": 0.0}
        self.profile = {key: float(value) for key, value in PROFILE_DEFAULTS["PLA"].items()}

    def test_negative_profile_values_are_rejected(self) -> None:
        for key in self.profile:
            profile = dict(self.profile)
            profile[key] = -0.01
            with self.subTest(key=key), self.assertRaises(ValueError):
                PriceCalculator().calculate(self.order, profile, False)

    def test_non_finite_profile_value_is_rejected(self) -> None:
        self.profile["quote_material"] = float("nan")
        with self.assertRaises(ValueError):
            PriceCalculator().calculate(self.order, self.profile, False)


if __name__ == "__main__":
    unittest.main()
