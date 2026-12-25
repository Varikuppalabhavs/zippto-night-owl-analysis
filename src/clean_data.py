import json
from pathlib import Path
import pandas as pd

RAW_DIR = Path("data/raw")
OUT_DIR = Path("data/cleaned")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def main():
    orders = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    log = {}
    log["raw_rows"] = int(len(orders))

    # 1. Raw UTC count (for Q11)
    created_raw = orders["created_at"].astype(str).str.strip()
    is_utc_raw = created_raw.str.endswith("Z")
    log["raw_utc_rows"] = int(is_utc_raw.sum())
    log["raw_legacy_pos_rows"] = int((orders["source_system"] == "legacy_pos").sum())

    # 2. Remove exact duplicate rows
    before_exact = len(orders)
    orders = orders.drop_duplicates().copy()
    log["exact_duplicates_removed"] = int(before_exact - len(orders))

    # 3. Standardize city spellings
    orders["city_raw"] = orders["city"]
    orders["city"] = orders["city"].astype(str).str.strip().str.lower().map(CITY_MAP)
    log["unmapped_city_rows"] = int(orders["city"].isna().sum())

    # 4. Normalize timestamps to IST
    created_str = orders["created_at"].astype(str).str.strip()
    is_utc = created_str.str.endswith("Z")

    dt_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
    dt_ist.loc[is_utc] = pd.to_datetime(created_str[is_utc], utc=True, errors="coerce").dt.tz_convert("Asia/Kolkata")
    dt_ist.loc[~is_utc] = pd.to_datetime(created_str[~is_utc], errors="coerce").dt.tz_localize("Asia/Kolkata")

    orders["is_utc_source"] = is_utc
    orders["created_at_ist"] = dt_ist
    orders["order_date_ist"] = dt_ist.dt.strftime("%Y-%m-%d")
    orders["order_hour_ist"] = dt_ist.dt.hour
    orders["is_night"] = orders["order_hour_ist"].between(0, 3)  # 00:00 to 03:59 IST
    orders["since_launch"] = dt_ist >= pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")

    start_dt = pd.Timestamp("2026-08-03 00:00:00", tz="Asia/Kolkata")
    orders["week_num"] = ((dt_ist - start_dt).dt.days // 7) + 1

    # 5. Remove test orders
    before_test = len(orders)
    orders["is_test"] = orders["is_test"].astype(bool)
    orders = orders[~orders["is_test"]].copy()
    log["test_orders_removed"] = int(before_test - len(orders))

    # 6. Deduplicate cross-system order_ids (prefer 'app' over 'legacy_pos')
    source_rank = orders["source_system"].map({"app": 0, "legacy_pos": 1}).fillna(9)
    orders["_source_rank"] = source_rank
    orders = orders.sort_values(["order_id", "_source_rank"])
    before_id_dedup = len(orders)
    orders = orders.drop_duplicates(subset=["order_id"], keep="first").drop(columns=["_source_rank"]).copy()
    log["cross_system_order_id_dups_removed"] = int(before_id_dedup - len(orders))
    log["total_duplicate_rows_removed"] = int(log["exact_duplicates_removed"] + log["cross_system_order_id_dups_removed"])

    # 7. Link refunds via base_order_id
    orders["base_order_id"] = orders["order_id"].astype(str).str.replace(r"-R$", "", regex=True)
    delivered_bases = set(orders.loc[orders["status"] == "DELIVERED", "base_order_id"])
    refund_bases = set(orders.loc[orders["status"] == "REFUNDED", "base_order_id"])
    log["refund_linked_to_delivered"] = int(len(refund_bases & delivered_bases))
    log["refund_total_unique_base_ids"] = int(len(refund_bases))

    log["final_cleaned_rows"] = int(len(orders))
    log["delivered_orders"] = int((orders["status"] == "DELIVERED").sum())
    log["refunded_rows"] = int((orders["status"] == "REFUNDED").sum())
    log["cancelled_rows"] = int((orders["status"] == "CANCELLED").sum())

    orders.to_csv(OUT_DIR / "orders_cleaned.csv", index=False)
    (OUT_DIR / "cleaning_log.json").write_text(json.dumps(log, indent=2), encoding="utf-8")

    print(json.dumps(log, indent=2))


if __name__ == "__main__":
    main()