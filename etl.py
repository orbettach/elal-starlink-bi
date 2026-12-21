"""
etl.py - EL AL ancillary sales project (BI course, Ruppin)
Reads the raw tables from data/raw, cleans them according to the team's final
treatment decisions (data quality chapter, 2026-12-09), adds calculated fields,
and writes each processed table to its own Excel file in data/dashboard.
Tables are joined in Tableau, not here. data/raw is never modified.
Only exact duplicate rows are removed; every other issue is filled or flagged.
"""
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
RAW = BASE / "data" / "raw"
OUT = BASE / "data" / "dashboard"
OUT.mkdir(parents=True, exist_ok=True)

# Reference date for age / membership years = last day of the data period (2024-2025)
REF_DATE = pd.Timestamp("2025-12-31")
UNKNOWN = "Unknown"


def full_years(start, ref=REF_DATE):
    """Whole years between a date and the reference date (checks if the anniversary passed)."""
    passed = (start.dt.month < ref.month) | ((start.dt.month == ref.month) & (start.dt.day <= ref.day))
    return (ref.year - start.dt.year - (~passed).astype(int)).astype("Int64")


# ---------------------------------------------------------------- 1. Read
fact = pd.read_excel(RAW / "fact_ancillary_sales.xlsx")
customers = pd.read_excel(RAW / "dim_customers.xlsx")
routes = pd.read_excel(RAW / "dim_routes.xlsx")
aircraft = pd.read_excel(RAW / "dim_aircraft.xlsx")
products = pd.read_excel(RAW / "dim_products.xlsx")
tables = {"fact_ancillary_sales": fact, "dim_customers": customers,
          "dim_routes": routes, "dim_aircraft": aircraft, "dim_products": products}
counts_before = {name: len(df) for name, df in tables.items()}

# ---------------------------------------------------------------- 2. Remove duplicates
# Decision: remove fully identical rows in every table (the only rows removed).
fact = fact.drop_duplicates().reset_index(drop=True)
customers = customers.drop_duplicates().reset_index(drop=True)
routes = routes.drop_duplicates()
aircraft = aircraft.drop_duplicates()
products = products.drop_duplicates()

# ---------------------------------------------------------------- 3. Missing values and outliers - fact
# Decision: quantity missing or outside the defined range 1-3 (values 7-9)
# -> replace with the median of the valid values, and flag quantity_fixed = 1.
valid_qty = fact["quantity"].between(1, 3)
qty_median = fact.loc[valid_qty, "quantity"].median()
fact["quantity_fixed"] = (~valid_qty).astype(int)
fact.loc[~valid_qty, "quantity"] = qty_median
fact["quantity"] = fact["quantity"].astype(int)
# Decision: missing categories -> "Unknown".
for col in ["cabin_class", "fare_type", "sales_channel"]:
    fact[col] = fact[col].fillna(UNKNOWN)

# ---------------------------------------------------------------- 4. Missing values - customers
# Decision: residence / customer_type missing -> most frequent value.
for col in ["residence", "customer_type"]:
    customers[col] = customers[col].fillna(customers[col].mode()[0])
# Decision: email_opt_in missing -> 0 (column stays 0/1).
customers["email_opt_in"] = customers["email_opt_in"].fillna(0).astype(int)
# Decision: membership_tier missing -> "Unknown".
customers["membership_tier"] = customers["membership_tier"].fillna(UNKNOWN)

# ---------------------------------------------------------------- 5. Logic checks (flag, do not change)
# Decision: club_join_date of not_member customers is not meaningful -> empty.
customers.loc[customers["membership_tier"] == "not_member", "club_join_date"] = pd.NaT
# Temporary join to the route / product (not saved) for the flags below.
fact = fact.merge(routes[["route_id", "haul_type"]], on="route_id", how="left")
fact = fact.merge(products[["product_id", "haul_type", "unit_price"]].rename(
    columns={"haul_type": "product_haul"}), on="product_id", how="left")
# Decision: product meant for another haul type than the route -> haul_mismatch = 1.
fact["haul_mismatch"] = (fact["product_haul"] != fact["haul_type"]).astype(int)
# Decision: upgrade product that does not fit the passenger's class / fare -> upgrade_mismatch = 1.
pid, cabin, fare = fact["product_id"], fact["cabin_class"], fact["fare_type"]
fact["upgrade_mismatch"] = (
    ((cabin == "Business") & pid.isin(["prd08", "prd09"]))
    | ((cabin == "Premium") & (pid == "prd08"))
    | ((pid == "prd07") & ~fare.isin(["Classic", UNKNOWN]))
).astype(int)

# ---------------------------------------------------------------- 6. Calculated fields
# fact: revenue, year, month, time_of_day, is_target_segment
fact["revenue"] = fact["quantity"] * fact["unit_price"]
fact["year"] = fact["purchase_date"].dt.year
fact["month"] = fact["purchase_date"].dt.month
hour = pd.to_datetime(fact["purchase_time"].astype(str), format="%H:%M:%S").dt.hour
fact["time_of_day"] = pd.cut(hour, bins=[-1, 5, 11, 17, 23],
                             labels=["Night", "Morning", "Afternoon", "Evening"]).astype(str)
fact["is_target_segment"] = ((fact["cabin_class"] == "Economy")
                             & (fact["haul_type"] == "Long_Haul")).astype(int)
# temporary join columns are dropped (they live in the dims)
fact = fact.drop(columns=["haul_type", "product_haul", "unit_price"])

# customers: age, age_group, is_member, member_group, membership_years, join_year
customers["age"] = full_years(customers["birth_date"])
customers["age_group"] = pd.cut(customers["age"].astype(int), bins=[17, 34, 49, 120],
                                labels=["18-34", "35-49", "50+"]).astype(str)
tier = customers["membership_tier"]
customers["is_member"] = pd.Series(pd.NA, index=customers.index, dtype="Int64")
customers.loc[tier == "not_member", "is_member"] = 0
customers.loc[~tier.isin(["not_member", UNKNOWN]), "is_member"] = 1
customers["member_group"] = tier.map(
    {"not_member": "Not member", "Regular": "Regular", UNKNOWN: UNKNOWN}).fillna("Silver+")
members = customers["is_member"] == 1
customers["membership_years"] = full_years(customers["club_join_date"]).where(members)
customers["join_year"] = customers["club_join_date"].dt.year.astype("Int64").where(members)

# ---------------------------------------------------------------- 7. Write (one Excel per table)
final = {"fact_ancillary_sales": fact, "dim_customers": customers,
         "dim_routes": routes, "dim_aircraft": aircraft, "dim_products": products}
# Only the fields used in the dashboard analyses are written (course guideline; same fields as model.txt).
# Source fields such as quantity, unit_price, purchase_date and the quality flags are used above
# to build the calculated fields and the checks, and are not needed in Tableau.
KEEP = {
    "fact_ancillary_sales": ["transaction_id", "route_id", "product_id", "customer_id", "cabin_class",
                             "sales_channel", "revenue", "year", "month", "time_of_day", "is_target_segment"],
    "dim_customers": ["customer_id", "residence", "customer_type", "email_opt_in", "age_group",
                      "is_member", "member_group", "join_year"],
    "dim_routes": ["route_id", "region", "haul_type", "aircraft_id"],
    "dim_aircraft": ["aircraft_id", "aircraft_model", "body_type"],
    "dim_products": ["product_id", "product_name", "category"],
}
for name, df in final.items():
    df[KEEP[name]].to_excel(OUT / f"{name}.xlsx", index=False, sheet_name=name)

print(f"{'table':<24}{'before':>8}{'after':>8}")
for name, df in final.items():
    print(f"{name:<24}{counts_before[name]:>8}{len(df):>8}")

# Self-check figures for the report
print("\nquantity missing:", fact["quantity"].isna().sum(),
      "| range:", fact["quantity"].min(), "-", fact["quantity"].max(),
      "| median used:", qty_median)
print("quantity_fixed:", fact["quantity_fixed"].sum(),
      "| haul_mismatch:", fact["haul_mismatch"].sum(),
      "| upgrade_mismatch:", fact["upgrade_mismatch"].sum(),
      "| is_target_segment:", fact["is_target_segment"].sum())
print("is_member:", customers["is_member"].value_counts(dropna=False).to_dict())
print("age_group:", customers["age_group"].value_counts().sort_index().to_dict())
print("not_member with empty club_join_date:",
      ((tier == "not_member") & customers["club_join_date"].isna()).sum())
