import json
from pathlib import Path
import pandas as pd

DATA_DIR = Path("data/raw")
pd.set_option("display.max_columns", 50)
pd.set_option("display.width", 160)

print("=== README.md ===")
print((DATA_DIR / "README.md").read_text(encoding="utf-8"))

print("\n=== cost_sheet.json ===")
print(json.dumps(json.loads((DATA_DIR / "cost_sheet.json").read_text(encoding="utf-8")), indent=2))

print("\n=== cost_rider_by_hour.csv ===")
print(pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv").to_string(index=False))

for name in ["stores.csv", "riders.csv", "customers.csv", "experiment_assignment.csv", "orders.csv"]:
    df = pd.read_csv(DATA_DIR / name, low_memory=False)
    print(f"\n=== {name} | {df.shape[0]:,} rows x {df.shape[1]} cols ===")
    print("Columns:", list(df.columns))
    nulls = df.isna().sum()
    print("Nulls:", nulls[nulls > 0].to_dict() or "None")
    print("Exact duplicate rows:", df.duplicated().sum())
    print(df.head(3).to_string(index=False))

orders = pd.read_csv(DATA_DIR / "orders.csv", low_memory=False)
print("\n=== KEY COLUMN VALUE COUNTS (orders.csv) ===")
for col in orders.columns:
    if any(k in col.lower() for k in ["city", "status", "type", "tz", "zone", "refund", "test", "hour", "channel"]):
        print(f"\n--- {col} ---")
        print(orders[col].value_counts(dropna=False).head(15).to_string())