"""
Creates sample_data/sales_2026.csv (12,480 rows) in the same format as the brief.
A real drop is built in: Electronics revenue falls in September, mostly in the South
(Earbuds X2 and Smartwatch Lite), so you can check DataPilot finds it.

Run:  python make_sample_data.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)  # fixed seed -> same file every time
N = 12_480

products = {
    "Electronics": [("Earbuds X2", 1999), ("Smartwatch Lite", 3499), ("Power Bank 10k", 1299), ("USB-C Cable", 299)],
    "Grocery": [("Millet Mix 1kg", 249), ("Cold-Pressed Oil 1L", 389), ("Organic Jaggery", 159)],
    "Fashion": [("Cotton Kurta", 899), ("Running Shoes", 2499), ("Denim Jeans", 1499)],
    "Home": [("Steel Bottle", 549), ("Bedsheet Set", 1199), ("LED Lamp", 799)],
}
regions = ["North", "South", "East", "West"]

dates = pd.to_datetime("2026-01-01") + pd.to_timedelta(rng.integers(0, 334, N), unit="D")  # Jan-Nov
cats = rng.choice(list(products), N, p=[0.3, 0.3, 0.2, 0.2])
rows = []
for d, c in zip(dates, cats):
    name, price = products[c][rng.integers(0, len(products[c]))]
    region = rng.choice(regions)
    units = int(rng.integers(1, 30))
    discount = float(rng.choice([0.0, 0.05, 0.10, 0.15]))
    # Built-in story: September South Electronics (two products) sells far less
    if d.month == 9 and c == "Electronics" and region == "South" and name in ("Earbuds X2", "Smartwatch Lite"):
        units = max(1, units // 5)
    rows.append((d.strftime("%Y-%m-%d"), region, c, name, units, price, discount))

df = pd.DataFrame(rows, columns=["order_date", "region", "category", "product", "units", "unit_price", "discount"])
df = df.sort_values("order_date").reset_index(drop=True)
out = Path(__file__).parent / "sample_data" / "sales_2026.csv"
out.parent.mkdir(exist_ok=True)
df.to_csv(out, index=False)
print(f"Saved {len(df):,} rows to {out}")
