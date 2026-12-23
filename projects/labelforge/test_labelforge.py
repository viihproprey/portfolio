"""Unit tests for LabelForge. Run: python -m unittest test_labelforge -v"""

import tempfile
import unittest
from pathlib import Path

import labelforge as lf

SAMPLE = """sku,name,price,weight_kg,quantity
DRY-001,Rolled oats 500g,6.90,0.50,2
SNK-101,Potato sticks 100g,3.10,0.10,1
BEV-202,Sparkling water 500ml,,0.52,3
"""


class ParseTests(unittest.TestCase):
    def test_parses_rows_and_types(self):
        products = lf.parse_products(SAMPLE)
        self.assertEqual(len(products), 3)
        self.assertEqual(products[0].sku, "DRY-001")
        self.assertAlmostEqual(products[0].price, 6.90)
        self.assertEqual(products[0].quantity, 2)
        self.assertIsNone(products[2].price)  # empty price is allowed

    def test_defaults_quantity_to_one(self):
        products = lf.parse_products("sku,name\nA-1,Widget\n")
        self.assertEqual(products[0].quantity, 1)

    def test_comma_decimal_separator(self):
        products = lf.parse_products('sku,name,price\nA-1,Widget,"12,50"\n')
        self.assertAlmostEqual(products[0].price, 12.50)

    def test_rejects_duplicate_sku_case_insensitive(self):
        with self.assertRaises(lf.LabelForgeError):
            lf.parse_products("sku,name\nA-1,One\na-1,Two\n")

    def test_rejects_missing_columns(self):
        with self.assertRaises(lf.LabelForgeError):
            lf.parse_products("code,title\nA-1,Widget\n")

    def test_rejects_bad_number_with_line_number(self):
        with self.assertRaisesRegex(lf.LabelForgeError, "line 2"):
            lf.parse_products("sku,name,price\nA-1,Widget,cheap\n")

    def test_rejects_empty_csv(self):
        with self.assertRaises(lf.LabelForgeError):
            lf.parse_products("sku,name\n")


class ZplTests(unittest.TestCase):
    def setUp(self):
        self.product = lf.Product("DRY-001", "Rolled oats 500g", 6.90, 0.50, 1)

    def test_label_structure(self):
        zpl = lf.product_to_zpl(self.product)
        self.assertTrue(zpl.startswith("^XA"))
        self.assertTrue(zpl.endswith("^XZ"))
        self.assertIn("^BCN", zpl)               # Code 128 barcode
        self.assertIn("DRY-001", zpl)
        self.assertIn("ROLLED OATS 500G", zpl)
        self.assertIn("$6.90", zpl)
        self.assertIn("0.50 kg", zpl)

    def test_label_size_in_dots(self):
        zpl = lf.product_to_zpl(self.product, width_mm=100, height_mm=60)
        self.assertIn(f"^PW{lf.mm_to_dots(100)}", zpl)
        self.assertIn(f"^LL{lf.mm_to_dots(60)}", zpl)
        self.assertEqual(lf.mm_to_dots(25.4), 203)

    def test_zpl_escape_strips_control_chars(self):
        self.assertEqual(lf.zpl_escape("A^B~C\\D"), "A B C D")

    def test_quantity_and_copies_multiply_labels(self):
        products = lf.parse_products(SAMPLE)  # quantities 2 + 1 + 3 = 6
        self.assertEqual(lf.build_zpl(products).count("^XA"), 6)
        self.assertEqual(lf.build_zpl(products, copies=2).count("^XA"), 12)

    def test_preview_contains_every_label(self):
        html_out = lf.build_preview_html(lf.parse_products(SAMPLE))
        self.assertEqual(html_out.count('class="label"'), 6)
        self.assertIn("ROLLED OATS 500G", html_out)


class CliTests(unittest.TestCase):
    def test_main_writes_zpl_and_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "products.csv"
            src.write_text(SAMPLE, encoding="utf-8")
            out, preview = Path(tmp) / "labels.zpl", Path(tmp) / "preview.html"
            rc = lf.main([str(src), "--out", str(out), "--preview", str(preview)])
            self.assertEqual(rc, 0)
            self.assertEqual(out.read_text().count("^XA"), 6)
            self.assertIn("LabelForge preview", preview.read_text())

    def test_main_reports_bad_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bad.csv"
            src.write_text("nope\n", encoding="utf-8")
            self.assertEqual(lf.main([str(src), "--out", str(Path(tmp) / "x.zpl")]), 1)


if __name__ == "__main__":
    unittest.main()
