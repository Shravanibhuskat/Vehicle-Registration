# data_prep.py
import os
import pandas as pd
import numpy as np

DATA_DIR = "data"
CATEGORY_CSV = os.path.join(DATA_DIR, "category_monthly.csv")
MAKER_CSV    = os.path.join(DATA_DIR, "manufacturer_monthly.csv")

OUT_CATEGORY = os.path.join(DATA_DIR, "category_growth.csv")
OUT_MAKERS   = os.path.join(DATA_DIR, "manufacturer_growth.csv")

def complete_months(df, key_col):
    df["month"] = pd.to_datetime(df["month"], format="%Y-%m")
    all_months = pd.DataFrame({"month": pd.period_range(df["month"].min(), df["month"].max(), freq="M").to_timestamp()})
    keys = df[key_col].unique()
    frames = []
    for k in keys:
        sub = df[df[key_col] == k][["month", "registrations"]].merge(all_months, on="month", how="right")
        sub[key_col] = k
        sub["registrations"] = sub["registrations"].fillna(0)
        frames.append(sub)
    return pd.concat(frames, ignore_index=True)

def add_growths(df, group_key):
    df = df.sort_values(["month"])
    df["QoQ_growth_pct"] = df.groupby(group_key)["registrations"].pct_change() * 100.0
    df["YoY_growth_pct"] = df.groupby(group_key)["registrations"].pct_change(4) * 100.0
    return df

def main():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR, exist_ok=True)

    if not (os.path.exists(CATEGORY_CSV) and os.path.exists(MAKER_CSV)):
        # Fallback: create mock data to ensure the app still runs if scraping failed
        print("[WARN] CSVs not found. Creating mock demo data.")
        months = pd.period_range("2023-01", "2025-07", freq="M").astype(str)
        demo_cat = []
        for m in months:
            for c in ["2W", "3W", "4W"]:
                demo_cat.append([m, c, np.random.randint(10000, 300000)])
        pd.DataFrame(demo_cat, columns=["month", "category", "registrations"]).to_csv(CATEGORY_CSV, index=False)

        demo_m = []
        makers = ["TVS", "BAJAJ", "HONDA", "TATA", "HYUNDAI", "MARUTI", "MAHINDRA"]
        for m in months:
            for mk in makers:
                demo_m.append([m, mk, np.random.randint(1000, 150000)])
        pd.DataFrame(demo_m, columns=["month", "manufacturer", "registrations"]).to_csv(MAKER_CSV, index=False)

    # Load
    cat = pd.read_csv(CATEGORY_CSV)
    mak = pd.read_csv(MAKER_CSV)

    # Normalize names
    cat["category"] = cat["category"].str.upper().str.replace("TWO WHEELER", "2W").str.replace("THREE WHEELER", "3W").str.replace("FOUR WHEELER", "4W")

    # Complete month series
    cat_full = complete_months(cat, "category")
    mak_full = complete_months(mak, "manufacturer")

    # Growths
    cat_growth = add_growths(cat_full, "category")
    mak_growth = add_growths(mak_full, "manufacturer")

    # Save
    cat_growth.to_csv(OUT_CATEGORY, index=False)
    mak_growth.to_csv(OUT_MAKERS, index=False)
    print(f"[OK] Wrote {OUT_CATEGORY} and {OUT_MAKERS}")

if __name__ == "__main__":
    main()
