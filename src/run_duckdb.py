"""M2: Execute DuckDB SQL scripts (sql/01-05), run statistical tests & 95% CIs, and verify KPIs."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from src.clean_orders import run_cleaning_pipeline
from src.cloud_bootstrap import ensure_cloud_data, is_local_raw_available
from src.config import CLEANED_DATA_DIR, RAW_DATA_DIR, REPO_ROOT, SQL_DIR


SQL_FILES = [
    "01_schema_views.sql",
    "02_unit_economics.sql",
    "03_night_window.sql",
    "04_experiment.sql",
    "05_case_questions.sql",
    "06_bonus_analysis.sql",
]


def get_duckdb_connection(
    ensure_cleaned: bool = True,
    force_cloud: bool = False,
    bundle_url: str | None = None,
    cache_root: Path | None = None,
) -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection initialized with sql/01..06."""
    local_mode = (not force_cloud) and is_local_raw_available()
    if local_mode:
        if ensure_cleaned and not (CLEANED_DATA_DIR / "orders_delivered.parquet").exists():
            run_cleaning_pipeline()
        raw_dir, cleaned_dir = RAW_DATA_DIR, CLEANED_DATA_DIR
    else:
        raw_dir, cleaned_dir = ensure_cloud_data(
            bundle_url=bundle_url, cache_root=cache_root, force_cloud=force_cloud
        )

    prev_cwd = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect(database=":memory:")
        raw_prefix = f"'{raw_dir.as_posix()}/"
        clean_prefix = f"'{cleaned_dir.as_posix()}/"
        recon_path = (cleaned_dir / "reconciliation.json").as_posix()
        cloud_audit_view = f"""CREATE OR REPLACE VIEW v_q10_q11_raw_audit AS
SELECT
    CAST(raw_rows AS BIGINT) AS raw_rows,
    CAST(raw_rows - raw_order_id_duplicates_total AS BIGINT) AS unique_raw_order_ids,
    CAST(raw_order_id_duplicates_total AS BIGINT) AS total_duplicate_order_rows,
    CAST(test_rows_raw AS DOUBLE) AS test_rows_raw,
    CAST(non_test_duplicate_rows_removed AS DOUBLE) AS non_test_duplicate_rows,
    CAST(raw_utc_rows_legacy_pos AS DOUBLE) AS raw_utc_rows
FROM read_json_auto('{recon_path}');"""

        for sql_file in SQL_FILES:
            sql_text = (SQL_DIR / sql_file).read_text(encoding="utf-8")
            if not local_mode:
                sql_text = sql_text.replace("'../", raw_prefix).replace("'data/cleaned/", clean_prefix)
                sql_text = sql_text.replace("orders_cleaned.parquet", "orders_delivered.parquet")
                sql_text = re.sub(
                    r"CREATE OR REPLACE VIEW v_q10_q11_raw_audit AS.*?FROM raw_orders;",
                    cloud_audit_view,
                    sql_text,
                    flags=re.DOTALL,
                )
            con.execute(sql_text)
        return con
    finally:
        os.chdir(prev_cwd)


def _welch_diff_with_ci(treat_vals: pd.Series, ctrl_vals: pd.Series, alpha: float = 0.05) -> dict:
    """Compute difference in means (treat - ctrl), Welch t/p, and 95% CI."""
    x1 = treat_vals.dropna().to_numpy(dtype=float)
    x2 = ctrl_vals.dropna().to_numpy(dtype=float)
    m1, m2 = float(np.mean(x1)), float(np.mean(x2))
    v1, v2 = float(np.var(x1, ddof=1)), float(np.var(x2, ddof=1))
    n1, n2 = len(x1), len(x2)
    diff = m1 - m2
    se = float(np.sqrt(v1 / n1 + v2 / n2))
    # Welch-Satterthwaite degrees of freedom
    num = (v1 / n1 + v2 / n2) ** 2
    den = ((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1)
    df = num / den
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df))
    t_stat, p_val = stats.ttest_ind(x1, x2, equal_var=False)
    rel_lift_pct = (100.0 * diff / m2) if m2 != 0 else 0.0
    return {
        "control_mean": m2,
        "treatment_mean": m1,
        "diff": diff,
        "ci95_low": diff - t_crit * se,
        "ci95_high": diff + t_crit * se,
        "rel_lift_pct": rel_lift_pct,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


def _prop_diff_with_ci(c1: int, n1: int, c2: int, n2: int, alpha: float = 0.05) -> dict:
    """Compute two-proportion difference (treat - ctrl), Z-stat, p-value, and 95% Wald CI."""
    p1, p2 = c1 / n1, c2 / n2
    diff = p1 - p2
    se_unpooled = float(np.sqrt(p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2))
    p_pool = (c1 + c2) / (n1 + n2)
    se_pooled = float(np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2)))
    z_crit = float(stats.norm.ppf(1.0 - alpha / 2.0))
    z_stat = diff / se_pooled
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
    return {
        "control_rate": p2,
        "treatment_rate": p1,
        "diff": diff,
        "ci95_low": diff - z_crit * se_unpooled,
        "ci95_high": diff + z_crit * se_unpooled,
        "rel_lift_pct": 100.0 * diff / p2 if p2 != 0 else 0.0,
        "z_stat": float(z_stat),
        "p_value": p_val,
    }


def run_all_queries() -> dict[str, pd.DataFrame]:
    """Execute all Q1-Q12 and summary views, assert zero NaNs on KPIs, and compute M4 stats."""
    con = get_duckdb_connection(ensure_cleaned=True)

    views_to_fetch = [
        "v_q01_delivered_orders",
        "v_q02_net_gmv_by_city_since_launch",
        "v_q03_night_share_since_launch",
        "v_q04_aov_since_launch",
        "v_q05_on_time_pct_since_launch",
        "v_q06_cm_per_order_since_launch",
        "v_q07_city_night_cm_ranking",
        "v_q08_night_repeat_rate",
        "v_q09_refund_rate_since_launch",
        "v_q10_q11_raw_audit",
        "v_q12_experiment_lift",
        "v_unit_economics_window_since_launch",
        "v_unit_economics_hour_band_since_launch",
        "v_unit_economics_city_window_since_launch",
        "v_unit_economics_city_hour_band_since_launch",
        "v_experiment_summary",
        "v_experiment_by_city",
        "v_experiment_randomisation_city",
        "v_experiment_pre_launch_balance",
        "v_experiment_weekly_novelty",
        "v_night_store_performance",
        "v_bonus_day_vs_night_users_summary",
    ]

    results: dict[str, pd.DataFrame] = {}
    for view in views_to_fetch:
        df = con.execute(f"SELECT * FROM {view}").df()
        if df.isna().any().any():
            raise AssertionError(f"Found NaN values in KPI view {view}:\n{df}")
        results[view] = df

    # 1. Randomisation & Sample Ratio Mismatch (SRM) checks
    rand_city = results["v_experiment_randomisation_city"]
    n_ctrl_tot = int(rand_city["control_users"].sum())
    n_treat_tot = int(rand_city["free_delivery_users"].sum())
    srm_chi2, srm_p = stats.chisquare([n_treat_tot, n_ctrl_tot], f_exp=[(n_treat_tot + n_ctrl_tot) / 2.0] * 2)
    city_chi2, city_p, _, _ = stats.chi2_contingency(
        rand_city[["control_users", "free_delivery_users"]].to_numpy()
    )

    # Pre-launch (Weeks 1-8) A/A balance checks
    pre_users = con.execute(
        "SELECT experiment_group, pre_orders, pre_gmv, pre_var_cm FROM v_experiment_pre_launch_user_level"
    ).df()
    pre_ctrl = pre_users[pre_users["experiment_group"] == "control"]
    pre_treat = pre_users[pre_users["experiment_group"] == "free_delivery"]
    pre_orders_df = con.execute(
        "SELECT experiment_group, gmv FROM order_economics WHERE since_launch = FALSE"
    ).df()
    pre_aov_res = _welch_diff_with_ci(
        pre_orders_df.loc[pre_orders_df["experiment_group"] == "free_delivery", "gmv"],
        pre_orders_df.loc[pre_orders_df["experiment_group"] == "control", "gmv"],
    )

    # 2. Post-launch A/B evaluation with 95% CIs (Conversion, Frequency, AOV, Margin, Day Spillover)
    exp_users = con.execute(
        "SELECT experiment_group, night_orders, day_orders, total_orders, night_var_cm FROM v_experiment_user_level"
    ).df()
    ctrl_u = exp_users[exp_users["experiment_group"] == "control"]
    treat_u = exp_users[exp_users["experiment_group"] == "free_delivery"]

    night_orders_df = con.execute(
        "SELECT experiment_group, gmv, var_contribution_margin FROM order_economics WHERE since_launch = TRUE AND order_window = 'Night'"
    ).df()
    ctrl_o = night_orders_df[night_orders_df["experiment_group"] == "control"]
    treat_o = night_orders_df[night_orders_df["experiment_group"] == "free_delivery"]

    conv_res = _prop_diff_with_ci(
        int((treat_u["night_orders"] > 0).sum()),
        len(treat_u),
        int((ctrl_u["night_orders"] > 0).sum()),
        len(ctrl_u),
    )
    freq_user_res = _welch_diff_with_ci(treat_u["night_orders"], ctrl_u["night_orders"])
    freq_buyer_res = _welch_diff_with_ci(
        treat_u.loc[treat_u["night_orders"] > 0, "night_orders"],
        ctrl_u.loc[ctrl_u["night_orders"] > 0, "night_orders"],
    )
    aov_res = _welch_diff_with_ci(treat_o["gmv"], ctrl_o["gmv"])
    margin_order_res = _welch_diff_with_ci(treat_o["var_contribution_margin"], ctrl_o["var_contribution_margin"])
    margin_user_res = _welch_diff_with_ci(treat_u["night_var_cm"], ctrl_u["night_var_cm"])
    day_spill_res = _welch_diff_with_ci(treat_u["day_orders"], ctrl_u["day_orders"])

    _, p_mw_night = stats.mannwhitneyu(treat_u["night_orders"], ctrl_u["night_orders"], alternative="two-sided")

    # 3. Weekly novelty check: compare early weeks (W9-W10) vs late weeks (W15-W16) & linear slope of weekly lift
    nov_df = results["v_experiment_weekly_novelty"]
    week_idx = np.arange(len(nov_df), dtype=float)
    lift_slope, _, lift_r, lift_trend_p, _ = stats.linregress(week_idx, nov_df["weekly_lift_pct"].to_numpy())

    ab_stats = {
        # Flat legacy keys for backward compatibility
        "night_orders_welch_t": freq_user_res["t_stat"],
        "night_orders_welch_p": freq_user_res["p_value"],
        "night_orders_mannwhitney_p": float(p_mw_night),
        "night_conversion_z": conv_res["z_stat"],
        "night_conversion_p": conv_res["p_value"],
        "day_orders_welch_t": day_spill_res["t_stat"],
        "day_orders_welch_p": day_spill_res["p_value"],
        "night_var_cm_welch_t": margin_order_res["t_stat"],
        "night_var_cm_welch_p": margin_order_res["p_value"],
        # Complete M4 structured readout
        "randomisation": {
            "control_users": n_ctrl_tot,
            "free_delivery_users": n_treat_tot,
            "srm_chi2": float(srm_chi2),
            "srm_p": float(srm_p),
            "city_balance_chi2": float(city_chi2),
            "city_balance_p": float(city_p),
            "pre_launch_orders_per_user": _welch_diff_with_ci(pre_treat["pre_orders"], pre_ctrl["pre_orders"]),
            "pre_launch_aov": pre_aov_res,
            "pre_launch_gmv_per_user": _welch_diff_with_ci(pre_treat["pre_gmv"], pre_ctrl["pre_gmv"]),
        },
        "metrics": {
            "conversion_rate": conv_res,
            "frequency_per_assigned_user": freq_user_res,
            "frequency_per_night_buyer": freq_buyer_res,
            "night_aov": aov_res,
            "var_cm_per_night_order": margin_order_res,
            "night_var_cm_per_user": margin_user_res,
            "day_orders_per_user": day_spill_res,
        },
        "novelty": {
            "early_2w_avg_lift_pct": float(nov_df["weekly_lift_pct"].iloc[:2].mean()),
            "late_2w_avg_lift_pct": float(nov_df["weekly_lift_pct"].iloc[-2:].mean()),
            "weekly_lift_slope_pct_per_week": float(lift_slope),
            "weekly_lift_trend_r": float(lift_r),
            "weekly_lift_trend_p": float(lift_trend_p),
        },
    }

    with open(CLEANED_DATA_DIR / "ab_stats.json", "w", encoding="utf-8") as f:
        json.dump(ab_stats, f, indent=2)

    # 4. Bonus 1: Do night users order more during the day too? (Cross-sectional + Pre/Post DiD)
    b_users = con.execute(
        "SELECT user_segment, pre_day_orders, post_day_orders, did_day_orders_change, pre_day_gmv, post_day_gmv, did_day_gmv_change FROM v_bonus_user_day_behavior"
    ).df()
    na_u = b_users[b_users["user_segment"] == "Night Adopter"]
    do_u = b_users[b_users["user_segment"] == "Day-Only User"]

    bonus_stats = {
        "night_adopter_users": len(na_u),
        "day_only_users": len(do_u),
        "post_day_orders_per_user": _welch_diff_with_ci(na_u["post_day_orders"], do_u["post_day_orders"]),
        "pre_day_orders_per_user": _welch_diff_with_ci(na_u["pre_day_orders"], do_u["pre_day_orders"]),
        "did_day_orders_change": _welch_diff_with_ci(na_u["did_day_orders_change"], do_u["did_day_orders_change"]),
        "post_day_gmv_per_user": _welch_diff_with_ci(na_u["post_day_gmv"], do_u["post_day_gmv"]),
        "did_day_gmv_change": _welch_diff_with_ci(na_u["did_day_gmv_change"], do_u["did_day_gmv_change"]),
    }
    with open(CLEANED_DATA_DIR / "bonus_stats.json", "w", encoding="utf-8") as f:
        json.dump(bonus_stats, f, indent=2)

    print("=== Q1-Q12 KPI RESULTS ===")
    for name, df in results.items():
        if name.startswith("v_q"):
            print(f"\n--- {name} ---")
            print(df.to_string(index=False))
    print("\n--- HOUR BAND UNIT ECONOMICS ---")
    print(results["v_unit_economics_hour_band_since_launch"].to_string(index=False))
    print("\n--- M4 EXPERIMENT WEEKLY NOVELTY ---")
    print(results["v_experiment_weekly_novelty"].to_string(index=False))
    print("\n--- M4 RANDOMISATION & CI SUMMARY ---")
    print(json.dumps(ab_stats, indent=2))
    print("\n--- BONUS 1: NIGHT ADOPTERS DAYTIME ORDERING ---")
    print(results["v_bonus_day_vs_night_users_summary"].to_string(index=False))
    print(json.dumps(bonus_stats, indent=2))
    return results


if __name__ == "__main__":
    run_all_queries()
