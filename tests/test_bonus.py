"""Tests for Bonus 1 (daytime spillover), Bonus 2 (4-week forecast), and Bonus 3 (Ask the Data)."""

from src.ask_data import answer_question, is_safe_readonly_sql
from src.forecast_demand import run_night_forecast
from src.run_duckdb import get_duckdb_connection


def test_bonus1_day_vs_night_users_sql() -> None:
    con = get_duckdb_connection(ensure_cleaned=True)
    # Ensure 06_bonus_analysis.sql is loaded
    from src.config import SQL_DIR
    con.execute((SQL_DIR / "06_bonus_analysis.sql").read_text(encoding="utf-8"))
    df = con.execute("SELECT * FROM v_bonus_day_vs_night_users_summary").df()
    assert len(df) == 2
    assert set(df["user_segment"]) == {"Night Adopter", "Day-Only User"}
    assert int(df["users"].sum()) == 42000


def test_bonus2_4week_forecast() -> None:
    fcast = run_night_forecast(horizon_days=28)
    assert fcast["horizon_days"] == 28
    assert len(fcast["city_summary"]) == 4
    for row in fcast["city_summary"]:
        assert row["forecast_4w_orders"] > 0
        assert row["forecast_4w_ci95_low"] <= row["forecast_4w_orders"] <= row["forecast_4w_ci95_high"]
    fut_days = [r for r in fcast["daily_series"] if r["kind"] == "Forecast"]
    assert len(fut_days) == 4 * 28


def test_bonus3_ask_data_intents_and_sql_guard() -> None:
    con = get_duckdb_connection(ensure_cleaned=True)
    from src.config import SQL_DIR
    con.execute((SQL_DIR / "06_bonus_analysis.sql").read_text(encoding="utf-8"))
    cur = con.cursor()

    for q in [
        "Do night users order more during the day?",
        "What is the 4-week night demand forecast?",
        "Tell me about store SBEN00",
        "Why did free delivery fail?",
        "Which city loses the most per night order?",
        "SELECT COUNT(*) AS n FROM orders_delivered",
    ]:
        res = answer_question(q, cur)
        assert res["answer"]
        assert len(res["df"]) > 0
        if "loses the most" in q:
            assert "Hyderabad" in res["answer"]

    ok, _ = is_safe_readonly_sql("DROP TABLE orders_delivered")
    assert not ok
    ok_multi, _ = is_safe_readonly_sql("SELECT 1; DROP TABLE orders_delivered")
    assert not ok_multi


def test_cloud_bootstrap_fallback(tmp_path) -> None:
    from src.cloud_bootstrap import build_data_bundle
    from src.run_duckdb import get_duckdb_connection

    bundle = build_data_bundle(tmp_path / "data_bundle.zip")
    con = get_duckdb_connection(
        ensure_cleaned=False,
        force_cloud=True,
        bundle_url=bundle.as_uri(),
        cache_root=tmp_path / "cloud_cache",
    )
    assert con.execute("SELECT delivered_orders FROM v_q01_delivered_orders").fetchone()[0] == 316981
    audit = con.execute("SELECT raw_rows, total_duplicate_order_rows, raw_utc_rows FROM v_q10_q11_raw_audit").fetchone()
    assert audit == (340249, 3702, 102224.0)
