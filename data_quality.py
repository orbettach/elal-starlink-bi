# -*- coding: utf-8 -*-
"""
data_quality.py - בדיקת איכות נתונים, פרויקט BI אל על (אור)
קורא את 5 קובצי ה-Excel מ-data/raw (קריאה בלבד), בודק כפילויות, מזהים,
ערכים חסרים וחריגים, ומדפיס טבלת ניטור. הטבלה מועתקת למסמך האפיון (report.pdf),
והסקריפט לא כותב קבצים, כדי שתיקיית project תישאר במבנה שהמרצה הגדיר.
"""
import sys
from pathlib import Path

import pandas as pd

# הדפסה תקינה של עברית בקונסול של Windows
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_rows", 100)

# =============================================================================
# 0. הגדרות: נתיבים יחסיים למיקום הסקריפט, והטווחים שהגדרנו בפרויקט
# =============================================================================
BASE_DIR = Path(__file__).parent
RAW_DIR = BASE_DIR / "data" / "raw"

TABLES = ["fact_ancillary_sales", "dim_customers", "dim_routes", "dim_aircraft", "dim_products"]

EXPECTED_COLUMNS = {
    "fact_ancillary_sales": ["transaction_id", "route_id", "product_id", "customer_id", "purchase_date",
                             "purchase_time", "quantity", "cabin_class", "fare_type", "sales_channel"],
    "dim_customers": ["customer_id", "gender", "birth_date", "residence", "customer_type",
                      "membership_tier", "club_join_date", "fly_card", "email_opt_in"],
    "dim_routes": ["route_id", "origin", "destination_city", "destination_country", "region",
                   "haul_type", "aircraft_id"],
    "dim_aircraft": ["aircraft_id", "aircraft_model", "body_type", "seats", "aircraft_in_use"],
    "dim_products": ["product_id", "product_name", "category", "haul_type", "unit_price"],
}

PRIMARY_KEYS = {
    "fact_ancillary_sales": "transaction_id",
    "dim_customers": "customer_id",
    "dim_routes": "route_id",
    "dim_aircraft": "aircraft_id",
    "dim_products": "product_id",
}

# (טבלה, עמודה) -> (טבלת מימד, עמודת מפתח)
FOREIGN_KEYS = [
    ("fact_ancillary_sales", "customer_id", "dim_customers", "customer_id"),
    ("fact_ancillary_sales", "route_id", "dim_routes", "route_id"),
    ("fact_ancillary_sales", "product_id", "dim_products", "product_id"),
    ("dim_routes", "aircraft_id", "dim_aircraft", "aircraft_id"),   # הקשר של פתית השלג
]

# הטווחים שהגדרנו (ערך מחוץ לטווח = חריג)
NUMERIC_RANGES = {("fact_ancillary_sales", "quantity"): (1, 3)}
DATE_RANGES = {
    ("fact_ancillary_sales", "purchase_date"): ("2024-01-01", "2025-12-31"),
    ("dim_customers", "birth_date"): ("1950-01-01", "2007-12-31"),
    ("dim_customers", "club_join_date"): ("2015-01-01", "2025-12-31"),
}
TIME_COLUMNS = [("fact_ancillary_sales", "purchase_time")]   # 00:00-23:59
ALLOWED_VALUES = {
    ("fact_ancillary_sales", "cabin_class"): {"Economy", "Premium", "Business"},
    ("fact_ancillary_sales", "fare_type"): {"Lite", "Classic", "Flex"},
    ("fact_ancillary_sales", "sales_channel"): {"Digital", "Non_Digital"},
    ("dim_customers", "membership_tier"): {"not_member", "Regular", "Silver", "Gold", "Platinum", "Top_Platinum"},
    ("dim_customers", "fly_card"): {0, 1},
    ("dim_customers", "email_opt_in"): {0, 1},
}

# עמודות מספריות (כמותיות) שעליהן מריצים IQR. דגלים 0/1 ומזהים לא נכללים.
IQR_COLUMNS = [
    ("fact_ancillary_sales", "quantity"),
    ("dim_products", "unit_price"),
    ("dim_aircraft", "seats"),
    ("dim_aircraft", "aircraft_in_use"),
]

# הסוג הלוגי של כל עמודה (מה שהעמודה מייצגת בפועל), בערכים: string, int, float, bool, datetime.
# הערות על ההבדל בין הסוג הלוגי לסוג ש-pandas קורא:
# - quantity הוא מספר שלם, אבל pandas קורא אותו כ-float כי יש בו ערכים חסרים (NaN הוא float).
# - email_opt_in הוא דגל 0/1 (bool), ומאותה סיבה (ערכים חסרים) נקרא כ-float.
# - fly_card הוא דגל 0/1 (bool) שנקרא כ-int (אין בו ערכים חסרים).
# - purchase_time הוא שעה ביום (datetime), אבל נשמר בקובץ כטקסט בפורמט HH:MM:SS, ולכן נקרא כ-string.
#   בסעיף 5 הסקריפט ממיר אותו לשעה כדי לבדוק שהוא בטווח 00:00-23:59.
# עמודה שלא מופיעה כאן (מזהים וקטגוריות) היא string.
LOGICAL_TYPES = {
    "quantity": "int", "unit_price": "int", "seats": "int", "aircraft_in_use": "int",
    "fly_card": "bool", "email_opt_in": "bool",
    "purchase_date": "datetime", "birth_date": "datetime", "club_join_date": "datetime",
    "purchase_time": "datetime",
}


def section(title):
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def pct(count, total):
    return round(100 * count / total, 2) if total else 0.0


# =============================================================================
# 1. טעינה: קריאת 5 הקבצים (קריאה בלבד) ובדיקה שהעמודות תואמות להגדרה
# =============================================================================
section("1. Loading raw files (read only)")
data = {}
for t in TABLES:
    df = pd.read_excel(RAW_DIR / f"{t}.xlsx")
    data[t] = df
    cols_ok = list(df.columns) == EXPECTED_COLUMNS[t]
    print(f"{t:<22} rows={len(df):>5}  cols={df.shape[1]:>2}  columns match spec: {'yes' if cols_ok else 'NO'}")
    if not cols_ok:
        print("   expected:", EXPECTED_COLUMNS[t])
        print("   found:   ", list(df.columns))

# =============================================================================
# 2. שורות כפולות: שורה שזהה לגמרי לשורה אחרת בכל העמודות
# =============================================================================
section("2. Duplicate rows (identical in all columns)")
dup_rows = {}
for t, df in data.items():
    n = int(df.duplicated().sum())
    dup_rows[t] = n
    print(f"{t:<22} duplicate rows={n:>3}  rows after removal={len(df) - n}")

# =============================================================================
# 3. תקינות מזהים: (א) מפתח ראשי כפול, (ב) מפתח זר שלא קיים בטבלת המימד
# =============================================================================
section("3a. Primary key duplicates")
pk_dups = {}
for t, key in PRIMARY_KEYS.items():
    df = data[t]
    n_dup_keys = int(df[key].duplicated().sum())
    n_same_row = int(df[df[key].duplicated(keep=False)].duplicated().sum())
    pk_dups[t] = n_dup_keys
    print(f"{t:<22} {key:<15} duplicate keys={n_dup_keys:>3} "
          f"(of them fully identical rows={n_same_row})  missing keys={int(df[key].isna().sum())}")

section("3b. Foreign keys not found in the dimension table (orphans)")
orphans = {}
for t, col, dim, dim_col in FOREIGN_KEYS:
    s = data[t][col]
    bad = s.notna() & ~s.isin(data[dim][dim_col])
    orphans[(t, col)] = int(bad.sum())
    print(f"{t}.{col:<12} -> {dim}.{dim_col:<12} orphans={int(bad.sum())}")

# =============================================================================
# 4. ערכים חסרים: ספירה ואחוז לכל עמודה (מתוך כל השורות הגולמיות)
# =============================================================================
section("4. Missing values (only columns with missing values are shown)")
for t, df in data.items():
    for c in df.columns:
        n = int(df[c].isna().sum())
        if n:
            print(f"{t:<22} {c:<16} missing={n:>3} ({pct(n, len(df))}%)")

# =============================================================================
# 5. חריגים לפי הטווחים שהגדרנו: מספרי, תאריכים, שעה, ורשימת ערכים מותרים
#    ערך חסר אינו נספר כחריג (הוא נספר בסעיף 4)
# =============================================================================
section("5. Range outliers (based on the ranges defined in the project)")
outlier_masks = {}   # (טבלה, עמודה) -> סדרה בוליאנית של שורות חריגות
outlier_method = {}  # (טבלה, עמודה) -> תיאור השיטה, להסבר


def add_outliers(key, mask, method):
    mask = mask.fillna(False).astype(bool)
    outlier_masks[key] = outlier_masks[key] | mask if key in outlier_masks else mask
    outlier_method[key] = f"{outlier_method[key]} + {method}" if key in outlier_method else method


for (t, c), (lo, hi) in NUMERIC_RANGES.items():
    s = data[t][c]
    mask = s.notna() & ((s < lo) | (s > hi))
    add_outliers((t, c), mask, f"range {lo}-{hi}")
    print(f"{t}.{c}: range {lo}-{hi} -> outliers={int(mask.sum())}, values: "
          f"{s[mask].value_counts().sort_index().to_dict()}")

for (t, c), (lo, hi) in DATE_RANGES.items():
    s = pd.to_datetime(data[t][c], errors="coerce")
    mask = s.notna() & ((s < lo) | (s > hi))
    add_outliers((t, c), mask, f"range {lo}..{hi}")
    print(f"{t}.{c}: range {lo}..{hi} -> outliers={int(mask.sum())} (min={s.min().date()}, max={s.max().date()})")

for t, c in TIME_COLUMNS:
    raw = data[t][c]
    parsed = pd.to_datetime(raw.astype(str), format="%H:%M:%S", errors="coerce")
    mask = raw.notna() & parsed.isna()        # שעה שלא ניתנת לקריאה = מחוץ ל-00:00-23:59
    add_outliers((t, c), mask, "valid time 00:00-23:59")
    print(f"{t}.{c}: valid time 00:00-23:59 -> outliers={int(mask.sum())} "
          f"(stored as {raw.dropna().map(type).iloc[0].__name__}, e.g. '{raw.dropna().iloc[0]}')")

for (t, c), allowed in ALLOWED_VALUES.items():
    s = data[t][c]
    mask = s.notna() & ~s.isin(allowed)
    add_outliers((t, c), mask, "allowed values")
    print(f"{t}.{c}: allowed {sorted(allowed, key=str)} -> outliers={int(mask.sum())}")

# =============================================================================
# 6. חריגים סטטיסטיים בשיטת IQR (טווח בין-רבעוני), לעמודות המספריות
#    IQR = Q3 - Q1. ערך חריג אם הוא < Q1 - 1.5*IQR או > Q3 + 1.5*IQR.
#    השיטה לא מניחה התפלגות נורמלית ולא מושפעת מהחריגים עצמם (רבעונים).
# =============================================================================
section("6. Statistical outliers - IQR method (Q1 - 1.5*IQR, Q3 + 1.5*IQR)")
for t, c in IQR_COLUMNS:
    s = data[t][c]
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    iqr = q3 - q1
    low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    mask = s.notna() & ((s < low) | (s > high))
    range_mask = outlier_masks.get((t, c))
    add_outliers((t, c), mask, "IQR")
    both = int((mask & range_mask).sum()) if range_mask is not None else None
    print(f"{t}.{c}: Q1={q1:g} Q3={q3:g} IQR={iqr:g} bounds=[{low:g}, {high:g}] -> IQR outliers={int(mask.sum())}"
          + (f", of them also out of defined range={both}" if both is not None else ""))
    if mask.any():
        print(f"   values: {s[mask].value_counts().sort_index().to_dict()}")
    if t == "dim_products" and mask.any():
        print("   note: these are the cabin-upgrade products (real prices) - statistical outlier, valid business-wise:")
        print("   " + data[t].loc[mask, ["product_id", "product_name", "unit_price"]].to_string(index=False)
              .replace("\n", "\n   "))

# =============================================================================
# 7. בדיקות עקביות לוגית בין עמודות וטבלאות
# =============================================================================
section("7. Logical consistency checks")
cust = data["dim_customers"]

# 7א. לקוח not_member לא יכול שיהיה לו תאריך הצטרפות למועדון -> נספר כחריג של club_join_date
mask = (cust["membership_tier"] == "not_member") & cust["club_join_date"].notna()
add_outliers(("dim_customers", "club_join_date"), mask, "not_member with join date")
print(f"7a. not_member customers with club_join_date: {int(mask.sum())} "
      f"(of {int((cust['membership_tier'] == 'not_member').sum())} not_member rows)"
      " -> counted in outliers_count of club_join_date")
print(f"    customers with no club_join_date at all: {int(cust['club_join_date'].isna().sum())}")

# טבלה מאוחדת של העסקאות עם המוצר והקו, לבדיקות 7ב ו-7ג (מכנה: כל 1,025 השורות הגולמיות)
fact = data["fact_ancillary_sales"]
merged = (fact
          .merge(data["dim_routes"][["route_id", "haul_type"]], on="route_id", how="left")
          .merge(data["dim_products"][["product_id", "product_name", "haul_type"]], on="product_id",
                 how="left", suffixes=("_route", "_product")))
fact_dedup_idx = ~fact.duplicated()

# 7ב. סוג הטיסה של המוצר (dim_products) מול סוג הטיסה של הקו (dim_routes)
mism = merged["haul_type_route"] != merged["haul_type_product"]
print(f"\n7b. product haul_type != route haul_type: {int(mism.sum())} of {len(merged)} raw rows "
      f"({pct(int(mism.sum()), len(merged))}%); "
      f"{int((mism & fact_dedup_idx.values).sum())} of {int(fact_dedup_idx.sum())} rows after removing duplicates")
print(pd.crosstab(merged["haul_type_route"], merged["haul_type_product"],
                  rownames=["route haul_type"], colnames=["product haul_type"]).to_string())

# 7ג. מחלקה מול מוצר שדרוג מחלקה: נוסע Business לא יכול לשדרג מ-Economy ל-Premium
upg = merged["product_name"].str.startswith("Cabin Upgrade", na=False)
biz_e2p = (merged["cabin_class"] == "Business") & (merged["product_name"] == "Cabin Upgrade Economy to Premium")
biz_p2b = (merged["cabin_class"] == "Business") & (merged["product_name"] == "Cabin Upgrade Premium to Business")
print(f"\n7c. Business transactions with 'Cabin Upgrade Economy to Premium': {int(biz_e2p.sum())} raw rows, "
      f"{int((biz_e2p & fact_dedup_idx.values).sum())} after removing duplicates")
print(f"    related - Business transactions with 'Cabin Upgrade Premium to Business': {int(biz_p2b.sum())} raw rows, "
      f"{int((biz_p2b & fact_dedup_idx.values).sum())} after removing duplicates")
print("    cabin_class x upgrade product (raw rows):")
print(pd.crosstab(merged.loc[upg, "product_name"], merged.loc[upg, "cabin_class"].fillna("(missing)")).to_string())

# =============================================================================
# 8. טבלת ניטור: שורה לכל עמודה בכל טבלה. האחוזים 0-100 מתוך כל השורות הגולמיות.
#    data_type = הסוג הלוגי של העמודה (string / int / float / bool / datetime).
# =============================================================================
section("8. Monitoring table")


def data_type(c):
    # הסוג הלוגי מהמילון LOGICAL_TYPES (ההסבר על float/טקסט נמצא בהערה שם)
    return LOGICAL_TYPES.get(c, "string")


rows = []
for t, df in data.items():
    n = len(df)
    for c in df.columns:
        miss = int(df[c].isna().sum())
        mask = outlier_masks.get((t, c))
        out = int(mask.sum()) if mask is not None else 0
        rows.append({
            "column": c,
            "table": t,
            "data_type": data_type(c),
            "missing_values_count": miss,
            "missing_values_perc": pct(miss, n),
            "outliers_count": out,
            "outliers_perc": pct(out, n),
        })
monitor = pd.DataFrame(rows, columns=["column", "table", "data_type", "missing_values_count",
                                      "missing_values_perc", "outliers_count", "outliers_perc"])
print(monitor.to_string(index=False))

print("\nOutlier method per column (columns not listed: no range defined, outliers_count = 0):")
for (t, c), m in outlier_method.items():
    print(f"   {t}.{c}: {m}")


# =============================================================================
# 9. בדיקות שפיות: השוואת התוצאות לספירות הצפויות
# =============================================================================
section("9. Sanity checks against expected counts")


def miss(t, c):
    return int(data[t][c].isna().sum())


checks = [
    ("fact duplicate rows = 25", dup_rows["fact_ancillary_sales"] == 25),
    ("fact rows after removal = 1000", len(fact) - dup_rows["fact_ancillary_sales"] == 1000),
    ("dim_customers duplicate rows = 1", dup_rows["dim_customers"] == 1),
    ("dim_customers rows after removal = 50", len(cust) - dup_rows["dim_customers"] == 50),
    ("quantity > 3 = 92", int((fact["quantity"] > 3).sum()) == 92),
    ("missing sales_channel = 57", miss("fact_ancillary_sales", "sales_channel") == 57),
    ("missing fare_type = 32", miss("fact_ancillary_sales", "fare_type") == 32),
    ("missing cabin_class = 31", miss("fact_ancillary_sales", "cabin_class") == 31),
    ("missing quantity = 16", miss("fact_ancillary_sales", "quantity") == 16),
    ("missing customer_type = 2", miss("dim_customers", "customer_type") == 2),
    ("missing membership_tier = 2", miss("dim_customers", "membership_tier") == 2),
    ("missing email_opt_in = 2", miss("dim_customers", "email_opt_in") == 2),
    ("missing residence = 1", miss("dim_customers", "residence") == 1),
    ("not_member with club_join_date = 30",
     int(((cust["membership_tier"] == "not_member") & cust["club_join_date"].notna()).sum()) == 30),
    ("no orphan foreign keys", all(v == 0 for v in orphans.values())),
]
for name, ok in checks:
    print(f"[{'V' if ok else 'X'}] {name}")
print(f"\n{sum(ok for _, ok in checks)} of {len(checks)} checks passed.")
