#!/usr/bin/env python3
"""LabelForge — turn a product CSV into Zebra ZPL labels + an HTML preview.

Usage:
    python labelforge.py products.csv --out labels.zpl --preview preview.html
    python labelforge.py products.csv --copies 2 --label-width-mm 100 --label-height-mm 60

Input CSV columns: sku,name,price,weight_kg,quantity
  - sku, name are required; price, weight_kg, quantity are optional.
  - quantity = how many labels to print for that row (default 1).

The .zpl file can be sent straight to a Zebra printer (raw TCP 9100, USB,
or Zebra Setup Utilities). The HTML preview lets you check the layout in a
browser before printing — no PDF step needed.

No third-party dependencies. Python 3.9+.
"""

from __future__ import annotations

import argparse
import csv
import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path

DPI = 203  # standard Zebra desktop printer resolution
MM_PER_INCH = 25.4


def mm_to_dots(mm: float, dpi: int = DPI) -> int:
    return round(mm / MM_PER_INCH * dpi)


@dataclass
class Product:
    sku: str
    name: str
    price: float | None = None
    weight_kg: float | None = None
    quantity: int = 1


class LabelForgeError(ValueError):
    pass


def parse_products(csv_text: str) -> list[Product]:
    reader = csv.DictReader(csv_text.splitlines())
    if reader.fieldnames is None:
        raise LabelForgeError("CSV is empty")
    fields = [f.strip().lower() for f in reader.fieldnames]
    if "sku" not in fields or "name" not in fields:
        raise LabelForgeError("CSV must have at least 'sku' and 'name' columns")

    products: list[Product] = []
    seen: set[str] = set()
    for line_no, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not any(row.values()):
            continue
        sku, name = row.get("sku", ""), row.get("name", "")
        if not sku or not name:
            raise LabelForgeError(f"line {line_no}: sku and name are required")
        if sku.lower() in seen:
            raise LabelForgeError(f"line {line_no}: duplicate SKU '{sku}'")
        seen.add(sku.lower())

        def num(key: str) -> float | None:
            raw = row.get(key, "")
            if raw == "":
                return None
            try:
                return float(raw.replace(",", "."))
            except ValueError:
                raise LabelForgeError(f"line {line_no}: '{key}' is not a number: {raw!r}")

        qty_raw = row.get("quantity", "")
        try:
            quantity = int(qty_raw) if qty_raw else 1
        except ValueError:
            raise LabelForgeError(f"line {line_no}: 'quantity' is not an integer: {qty_raw!r}")
        if quantity < 1:
            raise LabelForgeError(f"line {line_no}: quantity must be >= 1")

        products.append(Product(sku=sku, name=name, price=num("price"),
                                weight_kg=num("weight_kg"), quantity=quantity))
    if not products:
        raise LabelForgeError("CSV has no product rows")
    return products


def zpl_escape(text: str) -> str:
    """Strip ZPL control characters and non-ASCII that break ^FD fields."""
    text = text.replace("^", " ").replace("~", " ").replace("\\", " ")
    return text.encode("ascii", "ignore").decode("ascii").strip()


def format_price(price: float) -> str:
    return f"${price:,.2f}"


def format_weight(weight_kg: float) -> str:
    return f"{weight_kg:.2f} kg"


def product_to_zpl(p: Product, width_mm: float = 100, height_mm: float = 60) -> str:
    """One label. Layout: name (wrapped), SKU + Code 128 barcode, price/weight."""
    w, h = mm_to_dots(width_mm), mm_to_dots(height_mm)
    margin = mm_to_dots(4)
    name = zpl_escape(p.name).upper()
    sku = zpl_escape(p.sku).upper()
    lines = [
        "^XA",
        f"^PW{w}",
        f"^LL{h}",
        "^CI28",
        # Product name, up to 2 lines
        f"^FO{margin},{margin}^A0N,42,42^FB{w - 2 * margin},2,4,L^FD{name}^FS",
        # Divider
        f"^FO{margin},{mm_to_dots(20)}^GB{w - 2 * margin},3,3^FS",
        # Code 128 barcode with human-readable SKU under it
        f"^FO{margin},{mm_to_dots(24)}^BY3^BCN,{mm_to_dots(16)},Y,N,N^FD{sku}^FS",
    ]
    footer = []
    if p.price is not None:
        footer.append(format_price(p.price))
    if p.weight_kg is not None:
        footer.append(format_weight(p.weight_kg))
    if footer:
        lines.append(
            f"^FO{margin},{h - mm_to_dots(11)}^A0N,44,44^FD{'   '.join(footer)}^FS"
        )
    lines.append("^XZ")
    return "\n".join(lines)


def build_zpl(products: list[Product], copies: int = 1,
              width_mm: float = 100, height_mm: float = 60) -> str:
    labels = []
    for p in products:
        label = product_to_zpl(p, width_mm, height_mm)
        labels.extend([label] * (p.quantity * copies))
    return "\n".join(labels) + "\n"


def build_preview_html(products: list[Product], copies: int = 1) -> str:
    cards = []
    for p in products:
        meta = " · ".join(x for x in [
            format_price(p.price) if p.price is not None else "",
            format_weight(p.weight_kg) if p.weight_kg is not None else "",
        ] if x)
        barcode = "".join(
            f'<span style="width:{w}px"></span>'
            for w in _fake_bar_widths(p.sku)
        )
        for _ in range(p.quantity * copies):
            cards.append(f"""
    <div class="label">
      <div class="name">{html.escape(p.name.upper())}</div>
      <div class="barcode">{barcode}</div>
      <div class="sku">{html.escape(p.sku.upper())}</div>
      <div class="meta">{html.escape(meta)}</div>
    </div>""")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<title>LabelForge preview — {len(cards)} labels</title>
<style>
  body{{font-family:system-ui,sans-serif;background:#e8eaee;margin:24px}}
  h1{{font-size:1.2rem;color:#222}}
  .grid{{display:flex;flex-wrap:wrap;gap:14px}}
  .label{{background:#fff;border:1px solid #bbb;border-radius:8px;width:300px;
          padding:16px;text-align:center}}
  .name{{font-weight:700;font-size:1.05rem;min-height:2.4em}}
  .barcode{{display:flex;justify-content:center;align-items:stretch;height:56px;margin:8px 0 2px}}
  .barcode span{{background:#111;margin-right:2px}}
  .sku{{font-family:ui-monospace,monospace;letter-spacing:.12em}}
  .meta{{font-size:1.15rem;font-weight:700;margin-top:6px}}
</style></head><body>
<h1>LabelForge preview — {len(cards)} label(s). Check the layout, then send the .zpl file to the printer.</h1>
<div class="grid">{''.join(cards)}
</div></body></html>
"""


def _fake_bar_widths(sku: str) -> list[int]:
    """Deterministic pseudo-barcode widths for the preview only."""
    widths, seed = [], 7
    for ch in sku.upper():
        seed = (seed * 31 + ord(ch)) % 997
        widths.append(1 + seed % 4)
    return widths * 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CSV -> Zebra ZPL labels + HTML preview")
    ap.add_argument("csv_file", help="input CSV (sku,name,price,weight_kg,quantity)")
    ap.add_argument("--out", default="labels.zpl", help="output ZPL file (default labels.zpl)")
    ap.add_argument("--preview", default=None, help="also write an HTML preview to this path")
    ap.add_argument("--copies", type=int, default=1, help="extra copies of every label")
    ap.add_argument("--label-width-mm", type=float, default=100)
    ap.add_argument("--label-height-mm", type=float, default=60)
    args = ap.parse_args(argv)

    if args.copies < 1:
        ap.error("--copies must be >= 1")

    try:
        text = Path(args.csv_file).read_text(encoding="utf-8-sig")
        products = parse_products(text)
    except (OSError, LabelForgeError) as e:
        print(f"labelforge: error: {e}", file=sys.stderr)
        return 1

    zpl = build_zpl(products, args.copies, args.label_width_mm, args.label_height_mm)
    Path(args.out).write_text(zpl, encoding="ascii")
    total = sum(p.quantity for p in products) * args.copies
    print(f"Wrote {total} label(s) for {len(products)} product(s) to {args.out}")

    if args.preview:
        Path(args.preview).write_text(build_preview_html(products, args.copies),
                                       encoding="utf-8")
        print(f"Wrote preview to {args.preview}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
