"""M1: Reproducible cleaning pipeline for Zippto Night Owl.

Reads raw files strictly read-only from ../ (RAW_DATA_DIR) and writes
cleaned Parquet datasets plus reconciliation metadata into data/cleaned/.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from src.config import (
    CITY_CANONICAL_MAP,
    CLEANED_DATA_DIR,
    LAUNCH_TS_IST,
    NIGHT_HOURS,
    RAW_DATA_DIR,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def parse_timestamps_to_ist(df: pd.DataFrame) -> tuple[pd.Series, int]:
    """Convert mixed app (IST naive) and legacy_pos (UTC ISO-8601) timestamps to naive IST.

    Returns (created_at_ist Series, raw UTC row count).
    """
    is_app = df["source_system"] == "app"
    is_pos = df["source_system"] == "legacy_pos"
    if not (is_app | is_pos).all():
        unknown = df.loc[~(is_app | is_pos), "source_system"].unique().tolist()
        raise ValueError(f"Unexpected source_system values: {unknown}")

    utc_mask = df["created_at"].str.endswith("Z")
    if not (utc_mask == is_pos).all():
        raise ValueError("Mismatch between legacy_pos source_system and trailing 'Z' UTC timestamps.")

    ist_series = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    ist_series.loc[is_app] = pd.to_datetime(
        df.loc[is_app, "created_at"], format="%Y-%m-%d %H:%M:%S"
    )
    ist_series.loc[is_pos] = (
        pd.to_datetime(df.loc[is_pos, "created_at"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )

    if ist_series.isna().any():
        raise ValueError(f"Failed to parse {int(ist_series.isna().sum())} timestamps.")

    return ist_series, int(utc_mask.sum())


def standardize_city(city_series: pd.Series) -> pd.Series:
    """Strip whitespace, lowercase, and map to canonical city names."""
    cleaned = city_series.astype(str).str.strip().str.lower().map(CITY_CANONICAL_MAP)
    if cleaned.isna().any():
        unmapped = city_series[cleaned.isna()].unique().tolist()
        raise ValueError(f"Unmapped city values encountered: {unmapped}")
    return cleaned


def run_cleaning_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    out_dir: Path = CLEANED_DATA_DIR,
) -> dict:
    """Execute end-to-end M1 cleaning and write Parquet outputs + reconciliation JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Reading raw files read-only from %s", raw_dir)
    orders_raw = pd.read_csv(raw_dir / "orders.csv", low_memory=False)
    stores = pd.read_csv(raw_dir / "stores.csv")
    riders = pd.read_csv(raw_dir / "riders.csv")
    customers = pd.read_csv(raw_dir / "customers.csv")

    raw_rows = len(orders_raw)
    logger.info("Loaded orders.csv: %d raw rows", raw_rows)

    # 1. Timestamps -> IST
    orders = orders_raw.copy()
    orders["created_at_ist"], raw_utc_rows = parse_timestamps_to_ist(orders)
    logger.info("Parsed timestamps: %d UTC (legacy_pos) converted to IST", raw_utc_rows)

    # 2. Exact 04:00:00 IST boundary check
    boundary_0400_mask = (
        (orders["created_at_ist"].dt.hour == 4)
        & (orders["created_at_ist"].dt.minute == 0)
        & (orders["created_at_ist"].dt.second == 0)
    )
    boundary_0400_raw_count = int(boundary_0400_mask.sum())
    logger.info(
        "Exact 04:00:00 IST boundary check (raw): %d rows at exact 04:00:00 (night uses hour IN %s)",
        boundary_0400_raw_count,
        NIGHT_HOURS,
    )

    # 3. City standardization & referential validation against stores/riders
    orders["city"] = standardize_city(orders["city"])
    store_city_check = orders.merge(stores[["store_id", "city"]], on="store_id", suffixes=("", "_store"))
    if (store_city_check["city"] != store_city_check["city_store"]).any():
        raise AssertionError("City mismatch between orders and stores after standardization.")
    rider_city_check = orders.merge(riders[["rider_id", "city"]], on="rider_id", suffixes=("", "_rider"))
    if (rider_city_check["city"] != rider_city_check["city_rider"]).any():
        raise AssertionError("City mismatch between orders and riders after standardization.")

    # 4. Track raw-level duplicates (all rows) & non-test duplicates separately
    exact_full_row_dups = int(orders_raw.duplicated(keep="first").sum())
    raw_order_id_dups = int(orders.duplicated(subset=["order_id"], keep="first").sum())

    # Verify duplicate order_ids are substantively identical after city + IST normalization
    substantive_cols = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city",
        "created_at_ist",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_test",
    ]
    dup_groups = orders[orders.duplicated(subset=["order_id"], keep=False)]
    differing_groups = sum(
        1 for _, grp in dup_groups.groupby("order_id")
        if len(grp[substantive_cols].drop_duplicates()) > 1
    )
    if differing_groups > 0:
        raise AssertionError(f"Found {differing_groups} duplicate order_id groups differing on substantive fields!")

    # Deterministic sort before deduplication (prefer 'app' over 'legacy_pos' when keeping first)
    source_rank = {"app": 0, "legacy_pos": 1}
    orders["_src_rank"] = orders["source_system"].map(source_rank)
    orders = orders.sort_values(["order_id", "_src_rank", "created_at_ist"], kind="mergesort")

    # Path A counts: filter test orders first, then deduplicate
    test_rows_raw = int(orders["is_test"].sum())
    non_test_orders = orders[~orders["is_test"]].copy()
    non_test_dups_removed = int(non_test_orders.duplicated(subset=["order_id"], keep="first").sum())
    test_dups_removed = raw_order_id_dups - non_test_dups_removed

    # Deduplicate
    clean_orders = non_test_orders.drop_duplicates(subset=["order_id"], keep="first").drop(columns=["_src_rank"]).copy()

    # Validate customer referential integrity on cleaned non-test orders
    missing_cust = int((~clean_orders["customer_id"].isin(customers["customer_id"])).sum())
    if missing_cust > 0:
        raise AssertionError(f"Found {missing_cust} non-test orders missing from customers.csv")

    # Boundary check on cleaned orders
    boundary_0400_clean_count = int(
        (
            (clean_orders["created_at_ist"].dt.hour == 4)
            & (clean_orders["created_at_ist"].dt.minute == 0)
            & (clean_orders["created_at_ist"].dt.second == 0)
        ).sum()
    )
    logger.info(
        "Exact 04:00:00 IST boundary check (cleaned): %d rows",
        boundary_0400_clean_count,
    )

    # 5. Add derived temporal and linkage columns
    launch_ts = pd.Timestamp(LAUNCH_TS_IST)
    clean_orders["order_hour_ist"] = clean_orders["created_at_ist"].dt.hour.astype("int32")
    clean_orders["order_date_ist"] = clean_orders["created_at_ist"].dt.normalize()
    clean_orders["is_night_own_ts"] = clean_orders["order_hour_ist"].isin(NIGHT_HOURS)
    clean_orders["since_launch_own_ts"] = clean_orders["created_at_ist"] >= launch_ts

    clean_orders["base_order_id"] = clean_orders["order_id"].where(
        clean_orders["status"] != "REFUNDED",
        clean_orders["order_id"].str.removesuffix("-R"),
    )

    # Split convenience views
    orders_delivered = clean_orders[clean_orders["status"] == "DELIVERED"].copy()
    orders_refunded = clean_orders[clean_orders["status"] == "REFUNDED"].copy()
    orders_cancelled = clean_orders[clean_orders["status"] == "CANCELLED"].copy()

    # Verify 100% of refunds link to a cleaned delivered order
    unmatched_refunds = int((~orders_refunded["base_order_id"].isin(orders_delivered["order_id"])).sum())
    if unmatched_refunds > 0:
        raise AssertionError(f"Found {unmatched_refunds} refunded rows without matching delivered base_order_id.")

    # Verify zero delivered_minutes nulls in DELIVERED
    if orders_delivered["delivered_minutes"].isna().any():
        raise AssertionError("Found null delivered_minutes in DELIVERED orders.")

    # Write Parquet outputs
    clean_orders.to_parquet(out_dir / "orders_cleaned.parquet", index=False)
    orders_delivered.to_parquet(out_dir / "orders_delivered.parquet", index=False)
    orders_refunded.to_parquet(out_dir / "orders_refunded.parquet", index=False)

    reconciliation = {
        "raw_rows": raw_rows,
        "raw_utc_rows_legacy_pos": raw_utc_rows,
        "raw_ist_rows_app": raw_rows - raw_utc_rows,
        "raw_exact_full_row_duplicates": exact_full_row_dups,
        "raw_order_id_duplicates_total": raw_order_id_dups,
        "test_rows_raw": test_rows_raw,
        "test_rows_unique": int(orders[orders["is_test"]]["order_id"].nunique()),
        "test_duplicate_rows": test_dups_removed,
        "non_test_duplicate_rows_removed": non_test_dups_removed,
        "cleaned_total_rows": len(clean_orders),
        "cleaned_delivered_rows": len(orders_delivered),
        "cleaned_refunded_rows": len(orders_refunded),
        "cleaned_cancelled_rows": len(orders_cancelled),
        "boundary_0400_raw_count": boundary_0400_raw_count,
        "boundary_0400_clean_count": boundary_0400_clean_count,
        "ist_min": str(clean_orders["created_at_ist"].min()),
        "ist_max": str(clean_orders["created_at_ist"].max()),
        "delivered_ist_min": str(orders_delivered["created_at_ist"].min()),
        "delivered_ist_max": str(orders_delivered["created_at_ist"].max()),
    }

    with open(out_dir / "reconciliation.json", "w", encoding="utf-8") as f:
        json.dump(reconciliation, f, indent=2)

    logger.info("Reconciliation summary: %s", json.dumps(reconciliation))
    return reconciliation


if __name__ == "__main__":
    run_cleaning_pipeline()
