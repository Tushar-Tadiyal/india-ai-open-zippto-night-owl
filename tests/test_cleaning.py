"""Pytest invariants and reconciliation checks for M1 cleaned outputs."""

import json
from pathlib import Path

import pandas as pd
import pytest

from src.clean_orders import run_cleaning_pipeline
from src.config import CLEANED_DATA_DIR


@pytest.fixture(scope="module")
def cleaned_artifacts() -> dict:
    recon_path = CLEANED_DATA_DIR / "reconciliation.json"
    if not recon_path.exists():
        run_cleaning_pipeline()
    with open(recon_path, "r", encoding="utf-8") as f:
        recon = json.load(f)
    orders_clean = pd.read_parquet(CLEANED_DATA_DIR / "orders_cleaned.parquet")
    orders_deliv = pd.read_parquet(CLEANED_DATA_DIR / "orders_delivered.parquet")
    orders_ref = pd.read_parquet(CLEANED_DATA_DIR / "orders_refunded.parquet")
    return {
        "recon": recon,
        "orders_clean": orders_clean,
        "orders_deliv": orders_deliv,
        "orders_ref": orders_ref,
    }


def test_reconciliation_counts(cleaned_artifacts: dict) -> None:
    recon = cleaned_artifacts["recon"]
    assert recon["raw_rows"] == 340249
    assert recon["raw_utc_rows_legacy_pos"] == 102224
    assert recon["raw_order_id_duplicates_total"] == 3702
    assert recon["test_rows_raw"] == 917
    assert recon["non_test_duplicate_rows_removed"] == 3685
    assert recon["cleaned_total_rows"] == 335647
    assert recon["cleaned_delivered_rows"] == 316981
    assert recon["cleaned_refunded_rows"] == 10005
    assert recon["cleaned_cancelled_rows"] == 8661
    assert (
        recon["cleaned_delivered_rows"]
        + recon["cleaned_refunded_rows"]
        + recon["cleaned_cancelled_rows"]
        == recon["cleaned_total_rows"]
    )


def test_clean_table_invariants(cleaned_artifacts: dict) -> None:
    df = cleaned_artifacts["orders_clean"]
    deliv = cleaned_artifacts["orders_deliv"]
    ref = cleaned_artifacts["orders_ref"]

    assert len(df) == 335647
    assert df["order_id"].is_unique
    assert not df["is_test"].any()
    assert set(df["city"].unique()) == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    assert df["created_at_ist"].isna().sum() == 0

    assert len(deliv) == 316981
    assert deliv["delivered_minutes"].isna().sum() == 0
    assert (deliv["gmv"] > 0).all()

    assert len(ref) == 10005
    assert (ref["gmv"] < 0).all()
    assert ref["base_order_id"].isin(deliv["order_id"]).all()


def test_0400_boundary_check_logged(cleaned_artifacts: dict) -> None:
    recon = cleaned_artifacts["recon"]
    assert "boundary_0400_raw_count" in recon
    assert "boundary_0400_clean_count" in recon
    assert isinstance(recon["boundary_0400_clean_count"], int)
