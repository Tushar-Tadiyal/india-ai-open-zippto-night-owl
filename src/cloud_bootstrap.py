"""Cloud data bootstrap for Streamlit Community Cloud (Option B: GitHub Release bundle).

Locally reads raw data from ../ and cleaned outputs from data/cleaned/.
On Streamlit Cloud (where ../orders.csv does not exist), downloads and caches
data_bundle.zip from the public GitHub Release into .cloud_cache/.
"""

from __future__ import annotations

import os
import urllib.request
import zipfile
from pathlib import Path

from src.config import CLEANED_DATA_DIR, RAW_DATA_DIR, REPO_ROOT

DEFAULT_BUNDLE_URL = (
    "https://github.com/Tushar-Tadiyal/india-ai-open-zippto-night-owl/"
    "releases/download/v1.0-data/data_bundle.zip"
)

DIM_FILES = [
    "stores.csv",
    "customers.csv",
    "riders.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
]

CLEANED_FILES = [
    "orders_delivered.parquet",
    "orders_refunded.parquet",
    "ab_stats.json",
    "bonus_stats.json",
    "night_forecast.json",
    "reconciliation.json",
]


def is_local_raw_available() -> bool:
    """Return True when the read-only raw parent folder is available locally."""
    return (RAW_DATA_DIR / "orders.csv").exists() and (RAW_DATA_DIR / "stores.csv").exists()


def ensure_cloud_data(
    bundle_url: str | None = None,
    cache_root: Path | None = None,
    force_cloud: bool = False,
) -> tuple[Path, Path]:
    """Return (raw_dims_dir, cleaned_dir), downloading the GitHub Release bundle if needed."""
    if not force_cloud and is_local_raw_available():
        return RAW_DATA_DIR, CLEANED_DATA_DIR

    root = cache_root or (REPO_ROOT / ".cloud_cache")
    raw_dims_dir = root / "raw_dims"
    cleaned_dir = root / "cleaned"

    ready = (
        (cleaned_dir / "orders_delivered.parquet").exists()
        and (cleaned_dir / "reconciliation.json").exists()
        and (raw_dims_dir / "stores.csv").exists()
    )
    if ready:
        return raw_dims_dir, cleaned_dir

    root.mkdir(parents=True, exist_ok=True)
    url = bundle_url or os.environ.get("ZIPPTO_BUNDLE_URL") or DEFAULT_BUNDLE_URL
    zip_path = root / "data_bundle.zip"

    try:
        with urllib.request.urlopen(url, timeout=60) as resp, open(zip_path, "wb") as out_f:
            out_f.write(resp.read())
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"Could not download cloud data bundle from {url}. "
            "Upload .cloud_cache/data_bundle.zip as GitHub Release tag 'v1.0-data' first."
        ) from exc

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(root)

    return raw_dims_dir, cleaned_dir


def build_data_bundle(output_zip: Path | None = None) -> Path:
    """Create .cloud_cache/data_bundle.zip containing cleaned Parquets/JSONs and small dimension files."""
    out_path = output_zip or (REPO_ROOT / ".cloud_cache" / "data_bundle.zip")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in DIM_FILES:
            src = RAW_DATA_DIR / fname
            if not src.exists():
                raise FileNotFoundError(f"Missing dimension file: {src}")
            zf.write(src, arcname=f"raw_dims/{fname}")
        for fname in CLEANED_FILES:
            src = CLEANED_DATA_DIR / fname
            if not src.exists():
                raise FileNotFoundError(f"Missing cleaned artifact: {src}")
            zf.write(src, arcname=f"cleaned/{fname}")

    return out_path


if __name__ == "__main__":
    bundle = build_data_bundle()
    size_mb = bundle.stat().st_size / (1024 * 1024)
    print(f"Built {bundle} ({size_mb:.2f} MB)")
