# (C) 2026, bNovate
import unittest

from bnovate.bnovate.utils.quotations import get_optional_amount, get_section_tag, split_section_title


class TestQuotations(unittest.TestCase):
    def test_formats(self):
        for title in ["A) Header", "A)Header", "A. Header", "A - Header", "A – Header", "A: Header", "A Header", "  A) Header"]:
            self.assertEqual(get_section_tag(title), "A", title)

    def test_longer_tags(self):
        self.assertEqual(get_section_tag("A1) Header"), "A1")
        self.assertEqual(get_section_tag("12. Header"), "12")
        self.assertEqual(get_section_tag("2 Header"), "2")

    def test_no_tag(self):
        for title in ["", None, "Header", "Mise en service", "Options à l'achat (si besoin)", "1.5 mm cartridge", "a header", "A", "Le montant recommandé"]:
            self.assertEqual(get_section_tag(title), "", title)

    def test_optional_amount(self):
        # the amount is the quantity times the stored rate, not the list price
        self.assertEqual(get_optional_amount({"qty": 12, "rate": 2580.2, "price_list_rate": 2716}), 30962.4)
        self.assertEqual(get_optional_amount({"qty": 1, "rate": 18}), 18)
        self.assertEqual(get_optional_amount({}), 0)

    def test_split_section_title(self):
        for title in ["A) Header", "A)Header", "A. Header", "A - Header", "A Header"]:
            self.assertEqual(split_section_title(title), ("A", "Header"), title)
        self.assertEqual(split_section_title("Header"), ("", "Header"))
        self.assertEqual(split_section_title(None), ("", ""))
