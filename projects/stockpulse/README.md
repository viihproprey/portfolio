# StockPulse — Inventory Operations Dashboard

A single-file inventory dashboard that runs entirely in the browser. No build step, no dependencies, no server: open `index.html` or deploy it on GitHub Pages.

Built from real warehouse experience: the questions it answers are the ones that come up every shift — *what's running low, what is the stock worth, and where is the money sitting?*

## Features

- **KPI cards** — product count, units on hand, total stock value at cost, low-stock and out-of-stock counts
- **Live search & filters** — by name/SKU, category and status (in stock / low / out), with sorting by name, quantity or value
- **Reorder alerts** — every product at or below its reorder point, worst first
- **Stock value by category chart** — drawn on `<canvas>`, no chart library
- **Quantity adjustments** — +/− buttons per product, persisted in `localStorage`
- **Add products** — with duplicate-SKU validation
- **CSV import/export** — `sku,name,category,qty,reorder,cost`, quoted-cell aware parser
- **Responsive dark UI** — works on phone and desktop

## Run it

Open `index.html` in any modern browser. That's it.

To reset the fictional sample data, use the **↺ Reset sample** button.

## Tech

HTML · CSS · Vanilla JavaScript (ES2020+) · Canvas API · localStorage

*All sample products, SKUs and prices are fictional.*
