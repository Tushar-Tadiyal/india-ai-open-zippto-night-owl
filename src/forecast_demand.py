"""Bonus 2: 4-week (28-day) night demand forecast by city.

Uses the 56 post-launch daily observations (2026-09-28 to 2026-11-22 IST)
with an OLS day-of-week + linear trend model per city and 80%/95% prediction intervals.
Also models projected 4-week net profit under Current Promo Mix vs. Paid Delivery (INR 25).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from src.config import CLEANED_DATA_DIR, REPO_ROOT, SQL_DIR
from src.run_duckdb import get_duckdb_connection


def _build_design_matrix(dates: pd.Series, start_date: pd.Timestamp) -> np.ndarray:
    """Create [intercept, day_index, dow_0..dow_5] design matrix (Sunday is reference)."""
    t = (dates - start_date).dt.days.to_numpy(dtype=float)
    dow = dates.dt.dayofweek.to_numpy()
    cols = [np.ones(len(dates)), t]
    for d in range(6):
        cols.append((dow == d).astype(float))
    return np.column_stack(cols)


def run_night_forecast(horizon_days: int = 28) -> dict:
    """Fit per-city daily night demand models and forecast the next 4 weeks (28 days)."""
    prev = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = get_duckdb_connection(ensure_cleaned=True)
        con.execute((SQL_DIR / "06_bonus_analysis.sql").read_text(encoding="utf-8"))
        daily = con.execute("SELECT * FROM v_bonus_daily_night_demand").df()
        exp_city = con.execute("SELECT * FROM v_experiment_by_city").df()
        city_ue = con.execute("SELECT * FROM v_unit_economics_city_window_since_launch WHERE order_window = 'Night'").df()
        cost_params = con.execute("SELECT * FROM cost_params").df().iloc[0]
    finally:
        os.chdir(prev)

    daily["night_date"] = pd.to_datetime(daily["night_date"])
    start_date = daily["night_date"].min()
    max_hist_date = daily["night_date"].max()
    future_dates = pd.date_range(max_hist_date + pd.Timedelta(days=1), periods=horizon_days, freq="D")

    fixed_cost_per_store_night = float(cost_params["night_store_cost_per_store_per_night_inr"])
    stores_per_city = 4  # 4 night-enabled stores per city

    ctrl_map = exp_city[exp_city["experiment_group"] == "control"].set_index("city")
    blend_map = city_ue.set_index("city")

    daily_records = []
    city_summaries = []

    for city in sorted(daily["city"].unique()):
        cdf = daily[daily["city"] == city].sort_values("night_date").copy()
        X_hist = _build_design_matrix(cdf["night_date"], start_date)
        y_hist = cdf["night_orders"].to_numpy(dtype=float)

        # OLS fit
        beta, _, _, _ = np.linalg.lstsq(X_hist, y_hist, rcond=None)
        y_hat_hist = X_hist @ beta
        resid = y_hist - y_hat_hist
        dof = max(len(y_hist) - X_hist.shape[1], 1)
        s_err = float(np.sqrt(np.sum(resid**2) / dof))
        xtx_inv = np.linalg.pinv(X_hist.T @ X_hist)

        X_fut = _build_design_matrix(pd.Series(future_dates), start_date)
        y_fut = np.maximum(X_fut @ beta, 0.0)

        t95 = float(stats.t.ppf(0.975, dof))
        t80 = float(stats.t.ppf(0.90, dof))

        # Historical rows
        for dt, act, fit in zip(cdf["night_date"], y_hist, y_hat_hist):
            daily_records.append(
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "city": city,
                    "kind": "Actual",
                    "orders": float(act),
                    "fitted": float(fit),
                    "ci80_low": float(act),
                    "ci80_high": float(act),
                    "ci95_low": float(act),
                    "ci95_high": float(act),
                }
            )

        # Future rows with exact OLS prediction interval variance: s^2 * (1 + x^T (X^T X)^-1 x)
        fut_low95_list, fut_high95_list = [], []
        for idx, (dt, pred) in enumerate(zip(future_dates, y_fut)):
            x_row = X_fut[idx]
            pred_se = s_err * float(np.sqrt(1.0 + x_row @ xtx_inv @ x_row))
            l95 = max(0.0, float(pred - t95 * pred_se))
            h95 = float(pred + t95 * pred_se)
            l80 = max(0.0, float(pred - t80 * pred_se))
            h80 = float(pred + t80 * pred_se)
            fut_low95_list.append(l95)
            fut_high95_list.append(h95)
            daily_records.append(
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "city": city,
                    "kind": "Forecast",
                    "orders": float(pred),
                    "fitted": float(pred),
                    "ci80_low": l80,
                    "ci80_high": h80,
                    "ci95_low": l95,
                    "ci95_high": h95,
                }
            )

        # 4-week aggregate forecast & financial projection
        total_pred = float(np.sum(y_fut))
        # Aggregate uncertainty over 28 days
        agg_var = float(np.sum((s_err**2) * (1.0 + np.diag(X_fut @ xtx_inv @ X_fut.T))))
        agg_se = float(np.sqrt(agg_var))
        agg_l95 = max(0.0, total_pred - t95 * agg_se)
        agg_h95 = total_pred + t95 * agg_se

        # Paid-delivery adjustment (since Week 16 lift already decayed to ~0%, control volume ~= blended)
        blended_var_cm_ord = float(
            (
                blend_map.loc[city, "total_net_revenue"]
                - blend_map.loc[city, "total_rider_cost"]
                - blend_map.loc[city, "total_packaging_cost"]
            )
            / blend_map.loc[city, "orders"]
        )
        paid_var_cm_ord = float(ctrl_map.loc[city, "var_cm_per_night_order"])
        fixed_28d = float(stores_per_city * horizon_days * fixed_cost_per_store_night)

        # Conservative volume under INR 25 fee uses actual control share * 2 scaled by city trend
        # Wait: since W16 lift was -0.03%, control and treatment volumes converged -> use total_pred conservatively
        city_summaries.append(
            {
                "city": city,
                "hist_last_28d_orders": int(round(float(y_hist[-28:].sum()))),
                "forecast_4w_orders": int(round(total_pred)),
                "forecast_4w_ci95_low": int(round(agg_l95)),
                "forecast_4w_ci95_high": int(round(agg_h95)),
                "daily_avg_forecast": round(total_pred / horizon_days, 1),
                "trend_orders_per_week": round(float(beta[1] * 7.0), 1),
                "fixed_store_cost_4w": round(fixed_28d, 2),
                "proj_net_cm_current_mix": round(total_pred * blended_var_cm_ord - fixed_28d, 2),
                "proj_net_cm_paid_delivery": round(total_pred * paid_var_cm_ord - fixed_28d, 2),
            }
        )

    daily_df = pd.DataFrame(daily_records)
    summary_df = pd.DataFrame(city_summaries)

    # Weekly roll-up across all cities (Hist Weeks 9-16 + Forecast Weeks 17-20)
    daily_df["dt"] = pd.to_datetime(daily_df["date"])
    daily_df["week_start"] = daily_df["dt"].dt.to_period("W-SUN").apply(lambda p: p.start_time.strftime("%Y-%m-%d"))
    weekly_df = (
        daily_df.groupby(["week_start", "city", "kind"], as_index=False)
        .agg(
            orders=("orders", "sum"),
            ci95_low=("ci95_low", "sum"),
            ci95_high=("ci95_high", "sum"),
        )
        .sort_values(["week_start", "city"])
    )

    payload = {
        "horizon_days": horizon_days,
        "history_start": start_date.strftime("%Y-%m-%d"),
        "history_end": max_hist_date.strftime("%Y-%m-%d"),
        "forecast_start": future_dates[0].strftime("%Y-%m-%d"),
        "forecast_end": future_dates[-1].strftime("%Y-%m-%d"),
        "city_summary": summary_df.to_dict(orient="records"),
        "weekly_series": weekly_df.to_dict(orient="records"),
        "daily_series": daily_df.drop(columns=["dt", "week_start"]).to_dict(orient="records"),
    }

    CLEANED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CLEANED_DATA_DIR / "night_forecast.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    return payload


if __name__ == "__main__":
    res = run_night_forecast()
    print("=== 4-WEEK NIGHT DEMAND FORECAST (BY CITY) ===")
    print(pd.DataFrame(res["city_summary"]).to_string(index=False))
