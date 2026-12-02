"""Generate a synthetic B2B invoice dataset with the same shape as the original course dataset.

The original project used a private accounting export that cannot be published. This generator
creates fictional customers and products with *injected* patterns (segment size effects and
seasonality) so the demand model has a learnable signal. Results on this data demonstrate the
pipeline, not real-world performance.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ITEMS = {  # item: (category, list_price, base_daily_units)
    "Thermal Paper Roll 57mm": ("Paper Rolls", 21.0, 40),
    "Thermal Paper Roll 80mm": ("Paper Rolls", 32.0, 30),
    "Colored Paper Roll": ("Paper Rolls", 25.0, 15),
    "EAS Security Tag": ("Security", 3.5, 120),
    "EAS Label Sheet": ("Security", 10.0, 60),
    "Price Gun Labels": ("Labels", 6.0, 80),
    "Barcode Labels 1000pc": ("Labels", 45.0, 12),
    "POS Display Stand": ("Displays", 180.0, 3),
}
SEGMENTS = {"Hypermarket Chain": 3.0, "Supermarket": 1.6, "Independent Store": 0.7, "Wholesaler": 2.2}
SEG_DISCOUNT = {"Hypermarket Chain": 0.12, "Supermarket": 0.06, "Independent Store": 0.0, "Wholesaler": 0.15}
SEASON = {1: 0.85, 2: 0.9, 3: 1.0, 4: 1.05, 5: 1.0, 6: 0.95, 7: 0.9, 8: 0.95, 9: 1.1, 10: 1.15, 11: 1.3, 12: 1.4}


def generate(n_invoices: int = 1500, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    customers = [(f"Customer {i:03d}", rng.choice(list(SEGMENTS))) for i in range(1, 61)]
    dates = pd.date_range("2023-01-01", "2024-12-31", freq="D")
    rows = []
    for inv in range(n_invoices):
        name, seg = customers[rng.integers(len(customers))]
        date = dates[rng.integers(len(dates))]
        item = rng.choice(list(ITEMS))
        cat, price, base = ITEMS[item]
        lam = base * SEGMENTS[seg] * SEASON[date.month]
        qty = max(1, int(rng.poisson(lam)))
        unit = round(price * (1 - SEG_DISCOUNT[seg]) * rng.uniform(0.97, 1.03), 2)
        rows.append({"invoice_no": 10000 + inv, "invoice_type": "Invoice", "date": date, "customer": name,
                     "customer_segment": seg, "item": item, "category": cat, "quantity": qty,
                     "sales_price": unit, "amount": round(qty * unit, 2)})
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out = Path(__file__).parent / "synthetic_sales.csv"
    df = generate(args.n, args.seed)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} rows to {out}")
