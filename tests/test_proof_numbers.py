"""Offline checks for the numeric proofreader in scripts/round.py."""
import unittest
from types import SimpleNamespace

from unittest.mock import patch

# Import the proofreader without configuring any model families.
with patch.dict("sys.modules", installed=SimpleNamespace(FAMILIES={})):
    from scripts.round import strays


def check(printed, source):
    page = SimpleNamespace(get_text=lambda: printed)
    return strays(page, [source])


class ProofNumbers(unittest.TestCase):
    def test_source_exponent_is_part_of_the_value(self):
        self.assertEqual(check("0.00123", "rate = 1.23e-3"), [])
        self.assertEqual(check("0.00123", "42,1.23e-3,7"), [])

    def test_first_csv_column_does_not_absorb_part_of_the_mantissa(self):
        self.assertEqual(check("1.2345", "42,1234.5e-3,7"), [])

    def test_exponent_like_run_ids_do_not_interrupt_proofreading(self):
        self.assertEqual(check("0.45", "run id: 123e4567890  0.45"), [])
        self.assertEqual(check("123e4567890  0.45", "0.46"), ["0.45"])
        self.assertEqual(check("0.45", "123e-4567890  0.46"), ["0.45"])

    def test_lost_exponent_is_reported(self):
        self.assertEqual(check("1.23", "rate = 1.23e-3"), ["1.23"])

    def test_wrong_printed_exponent_keeps_original_spelling(self):
        self.assertEqual(check("1.23E+3", "1.23"), ["1.23E+3"])

    def test_round_to_last_printed_digit_at_the_given_exponent(self):
        self.assertEqual(check("1.23e-3", "0.001234"), [])
        self.assertEqual(check("1.23e-3", "0.001236"), ["1.23e-3"])
        self.assertEqual(check("1.20E+3", "1204"), [])
        self.assertEqual(check("1.20E+3", "1206"), ["1.20E+3"])

    def test_integer_mantissa_and_pdf_minus_sign(self):
        self.assertEqual(check("2e−4", "0.0002"), [])
        self.assertEqual(check("2e−4", "0.002"), ["2e−4"])

    def test_decimal_percentage_and_small_label(self):
        self.assertEqual(check("Fig 2   12.3%   1,234.50", "0.123   1234.502"), [])
        self.assertEqual(check("12.3%", "1.23e-1"), [])
        self.assertEqual(check("4.52   4.52", "4.53"), ["4.52"])

    def test_minus_sign_is_part_of_the_value(self):
        self.assertEqual(check("−4.52", "-4.52"), [])
        self.assertEqual(check("-4.52", "delta = -4.52"), [])
        self.assertEqual(check("−4.52", "4.52"), ["−4.52"])
        self.assertEqual(check("4.52", "-4.52"), ["4.52"])
        self.assertEqual(check("−12.3%", "-0.123"), [])
        self.assertEqual(check("−12.3%", "0.123"), ["−12.3"])
        self.assertEqual(check("−.5", "-0.5"), [])
        self.assertEqual(check("−.5", "0.5"), ["−.5"])
        self.assertEqual(check("−1.23e-3", "-0.00123"), [])
        self.assertEqual(check("−1.23e-3", "0.00123"), ["−1.23e-3"])

    def test_negative_integer_is_not_a_small_label(self):
        self.assertEqual(check("−25", "-25"), [])
        self.assertEqual(check("−25", "25"), ["−25"])
        self.assertEqual(check("−5", "5"), [])

    def test_range_and_date_hyphens_are_not_signs(self):
        self.assertEqual(check("3-5", "3 5"), [])
        self.assertEqual(check("2026-12-30", "2026 12 30"), [])
