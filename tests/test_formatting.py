from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from c_assignment_reviewer.formatting import check_product_table


class RelativeTableTests(unittest.TestCase):
    def check(self, output, price=13.5, day=9):
        return check_product_table(output, 583, price, 2019, 4, day)

    def test_extra_tabs_and_slash_date_are_accepted(self):
        shifted = "\tItem\tUnit\t\tPurchase\n\t\tPrice\t\tDate\n\t583\t$  13.50\t20190409"
        self.assertTrue(self.check(shifted)["passed"])
        slash = "Item\tUnit\t\tPurchase\n\tPrice\t\tDate\n583\t$  13.50\t2019/04/09"
        self.assertTrue(self.check(slash)["passed"])

    def test_drift_reverse_date_missing_zero_and_price_width(self):
        header = "Item\tUnit\t\tPurchase\n\tPrice\t\tDate\n"
        self.assertFalse(self.check(header + "583\t\t$  13.50\t20190409")["relative_alignment_ok"])
        self.assertFalse(self.check(header + "583\t$  13.50\t20190904")["date_ok"])
        self.assertFalse(self.check(header + "583\t$  13.50\t2019/4/9")["date_ok"])
        self.assertFalse(self.check(header + "583\t$13.50\t20190409")["price_field_ok"])

    def test_max_price_still_requires_same_date_column(self):
        header = "Item\tUnit\t\tPurchase\n\tPrice\t\tDate\n"
        self.assertTrue(self.check(header + "583\t$9999.99\t20190409", price=9999.99)["passed"])
        self.assertFalse(self.check(header + "583\t$9999.99\t\t20190409", price=9999.99)["relative_alignment_ok"])


if __name__ == "__main__":
    unittest.main()
