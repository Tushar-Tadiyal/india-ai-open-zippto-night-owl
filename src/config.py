"""Shared configuration and path definitions for Zippto Night Owl."""

from pathlib import Path
import json

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = REPO_ROOT.parent  # Read-only parent folder: Tushar Accio Project/
CLEANED_DATA_DIR = REPO_ROOT / "data" / "cleaned"
SQL_DIR = REPO_ROOT / "sql"
REPORTS_DIR = REPO_ROOT / "reports"
NOTES_DIR = REPO_ROOT / "notes"

LAUNCH_TS_IST = "2026-09-28 00:00:00"
NIGHT_HOURS = (0, 1, 2, 3)

CITY_CANONICAL_MAP = {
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


def load_cost_sheet() -> dict:
    """Load read-only cost_sheet.json from the parent raw data directory."""
    with open(RAW_DATA_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        return json.load(f)
