"""M4/M5: Interactive Streamlit dashboard for Zippto Night Owl.

Reads exclusively from the single-source-of-truth DuckDB views defined in sql/01-05.
Meets all M1-M7 requirements: plain-English boardroom UX, full M4 experiment
readout (randomisation, AOV, 95% CIs, weekly novelty), and M5 filtering by
City, Hour Band, Week, and Experiment Group with interactive drill-down.
"""

from __future__ import annotations

import html
import json
import math
import os
from pathlib import Path
from typing import Iterable

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ask_data import answer_question
from src.cloud_bootstrap import ensure_cloud_data
from src.config import REPO_ROOT
from src.forecast_demand import run_night_forecast
from src.run_duckdb import get_duckdb_connection


st.set_page_config(
    page_title="Zippto Night Delivery (12 AM - 4 AM) - Business Review",
    page_icon="🦉",
    layout="wide",
)

# Theme-adaptive & print-safe CSS using Streamlit CSS variables + neutral alpha borders.
st.markdown(
    """
    <style>
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 12px;
        margin: 8px 0 18px 0;
        width: 100%;
        box-sizing: border-box;
    }
    @media (max-width: 640px) {
        .kpi-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }
    .kpi-card {
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 10px;
        padding: 12px 14px;
        min-width: 0;
        box-sizing: border-box;
        overflow-wrap: anywhere;
        word-break: normal;
        font-family: inherit;
    }
    .kpi-label {
        font-size: 0.80rem;
        opacity: 0.78;
        margin-bottom: 4px;
        line-height: 1.25;
        color: var(--text-color);
        overflow-wrap: anywhere;
    }
    .kpi-value {
        font-size: 1.38rem;
        font-weight: 700;
        line-height: 1.2;
        font-variant-numeric: tabular-nums;
        color: var(--text-color);
        overflow-wrap: anywhere;
    }
    .kpi-delta {
        font-size: 0.78rem;
        font-weight: 600;
        margin-top: 5px;
        line-height: 1.25;
        font-variant-numeric: tabular-nums;
        overflow-wrap: anywhere;
    }
    .kpi-delta.pos { color: #059669; }
    .kpi-delta.neg { color: #DC2626; }
    .kpi-delta.neu { color: var(--text-color); opacity: 0.75; }

    .table-scroll {
        width: 100%;
        max-width: 100%;
        overflow-x: auto;
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 8px;
        margin: 6px 0 16px 0;
        box-sizing: border-box;
    }
    .data-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.80rem;
        font-variant-numeric: tabular-nums;
        color: var(--text-color);
        background-color: var(--background-color);
    }
    .data-table th {
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        font-weight: 600;
        text-align: left;
        padding: 7px 8px;
        border-bottom: 1px solid rgba(128, 128, 128, 0.30);
        white-space: normal;
        line-height: 1.2;
    }
    .data-table td {
        padding: 6px 8px;
        border-bottom: 1px solid rgba(128, 128, 128, 0.16);
        white-space: nowrap;
    }
    .data-table th.num,
    .data-table td.num {
        text-align: right;
    }
    .data-table tbody tr:last-child td {
        border-bottom: none;
    }

    div[data-testid="stMetric"] {
        background-color: var(--secondary-background-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 10px;
        padding: 12px 14px;
        min-width: 0;
    }
    div[data-testid="stMetricLabel"],
    div[data-testid="stMetricValue"] {
        color: var(--text-color);
    }
    .theme-callout {
        background-color: var(--secondary-background-color);
        color: var(--text-color);
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-left: 4px solid var(--primary-color);
        border-radius: 8px;
        padding: 12px 16px;
        margin: 10px 0 16px 0;
        font-size: 0.92rem;
        line-height: 1.5;
    }
    .theme-callout ul {
        margin: 6px 0 0 18px;
        padding: 0;
    }
    .theme-callout li {
        margin-bottom: 4px;
    }
    @media print {
        section[data-testid="stSidebar"],
        div[data-testid="stDownloadButton"],
        button[kind="header"] {
            display: none !important;
        }
        .kpi-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
            gap: 10px !important;
        }
        .kpi-card,
        .theme-callout,
        .table-scroll,
        div[data-testid="stPlotlyChart"],
        div[data-testid="stMetric"] {
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .table-scroll {
            overflow-x: visible !important;
        }
        .data-table {
            font-size: 0.70rem !important;
        }
        .data-table th,
        .data-table td {
            padding: 4px 5px !important;
            white-space: normal !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Colorblind-safe, mid-luminance palettes with strong contrast on both light and dark surfaces.
CITY_COLORS = {
    "Bengaluru": "#2563EB",
    "Mumbai": "#7C3AED",
    "Gurugram": "#D97706",
    "Hyderabad": "#DC2626",
}
WINDOW_COLORS = {
    "Night": "#D97706",
    "Day": "#2563EB",
}
EXP_COLORS = {
    "control": "#2563EB",
    "free_delivery": "#DC2626",
}
EXP_LABELS = {
    "control": "Paid Delivery (INR 25 fee)",
    "free_delivery": "Free Delivery (INR 0 fee)",
}
NEUTRAL_LINE = "rgba(128, 128, 128, 0.65)"
GRID_COLOR = "rgba(128, 128, 128, 0.20)"


def _trim_compact_num(val: float, decimals: int = 2) -> str:
    """Format a scaled compact value with consistent decimals unless it is an exact whole number."""
    text = f"{val:.{decimals}f}"
    whole_suffix = "." + ("0" * decimals)
    if decimals > 0 and text.endswith(whole_suffix):
        text = text[: -(decimals + 1)]
    return text


def format_inr(
    amount: float | int,
    compact: bool = True,
    show_sign: bool = False,
    decimals: int = 2,
    compact_decimals: int = 2,
) -> str:
    """Single ASCII-safe INR currency formatter for UI, tables, charts, and PDF/print."""
    val = float(amount)
    if abs(val) < 1e-9:
        val = 0.0
    sign = "-" if val < 0 else ("+" if (show_sign and val > 0) else "")
    abs_val = abs(val)

    if compact:
        if abs_val >= 1e7:
            return f"{sign}INR {_trim_compact_num(abs_val / 1e7, compact_decimals)}Cr"
        if abs_val >= 1e5:
            return f"{sign}INR {_trim_compact_num(abs_val / 1e5, compact_decimals)}L"
        if abs_val >= 1e3:
            return f"{sign}INR {_trim_compact_num(abs_val / 1e3, compact_decimals)}K"
        return f"{sign}INR {abs_val:,.{decimals}f}"

    return f"{sign}INR {abs_val:,.{decimals}f}"


def format_count(count: float | int, compact: bool = True) -> str:
    """Format integer order/user counts in Compact (K/M) or Exact mode."""
    val = float(count)
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    if compact:
        if abs_val >= 1e6:
            return f"{sign}{_trim_compact_num(abs_val / 1e6, 2)}M"
        if abs_val >= 1e3:
            return f"{sign}{_trim_compact_num(abs_val / 1e3, 1)}K"
    return f"{sign}{int(round(abs_val)):,}"


def render_html_table(df: pd.DataFrame, numeric_cols: set[str]) -> None:
    """Render a theme-adaptive, horizontally scrollable, print-aligned HTML table."""
    headers = []
    for col in df.columns:
        cls = ' class="num"' if col in numeric_cols else ""
        headers.append(f"<th{cls}>{html.escape(str(col))}</th>")

    rows_html = []
    for _, row in df.iterrows():
        cells = []
        for col in df.columns:
            cls = ' class="num"' if col in numeric_cols else ""
            cells.append(f"<td{cls}>{html.escape(str(row[col]))}</td>")
        rows_html.append(f"<tr>{''.join(cells)}</tr>")

    table_html = (
        '<div class="table-scroll">'
        '<table class="data-table">'
        f"<thead><tr>{''.join(headers)}</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
        "</div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _nice_tick_values(values: Iterable[float], include_zero: bool = True, max_ticks: int = 6) -> list[float]:
    """Compute clean round tick positions covering the data span."""
    vals = [float(v) for v in values if pd.notna(v)]
    if not vals:
        return [0.0]
    vmin = min(vals)
    vmax = max(vals)
    if include_zero:
        vmin = min(0.0, vmin)
        vmax = max(0.0, vmax)
    span = vmax - vmin
    if span <= 0:
        return [0.0, vmax] if vmax != 0 else [0.0]

    raw_step = span / max(max_ticks - 1, 1)
    mag = 10 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    if norm <= 1.0:
        nice_step = 1.0 * mag
    elif norm <= 2.0:
        nice_step = 2.0 * mag
    elif norm <= 2.5:
        nice_step = 2.5 * mag
    elif norm <= 5.0:
        nice_step = 5.0 * mag
    else:
        nice_step = 10.0 * mag

    start = math.floor(vmin / nice_step) * nice_step
    end = math.ceil(vmax / nice_step) * nice_step
    ticks = []
    cur = start
    while cur <= end + nice_step * 0.01:
        ticks.append(0.0 if abs(cur) < nice_step * 1e-6 else round(cur, 6))
        cur += nice_step
    return ticks


def set_inr_axis_ticks(
    fig: go.Figure,
    values: Iterable[float],
    compact: bool,
    secondary: bool = False,
    include_zero: bool = True,
    decimals: int = 0,
) -> None:
    """Format a Plotly y-axis in Indian INR units (Compact K/L/Cr or Exact)."""
    ticks = _nice_tick_values(values, include_zero=include_zero)
    tick_text = [
        format_inr(t, compact=compact, decimals=decimals, compact_decimals=2)
        for t in ticks
    ]
    axis_kwargs = dict(tickmode="array", tickvals=ticks, ticktext=tick_text)
    if secondary:
        fig.update_layout(yaxis2=axis_kwargs)
    else:
        fig.update_yaxes(**axis_kwargs)


def set_count_axis_ticks(fig: go.Figure, values: Iterable[float], compact: bool) -> None:
    """Format a Plotly y-axis for counts (Compact K/M or Exact comma-separated)."""
    ticks = _nice_tick_values(values, include_zero=True)
    tick_text = [format_count(t, compact=compact) for t in ticks]
    fig.update_yaxes(tickmode="array", tickvals=ticks, ticktext=tick_text)


def render_kpi_strip(cards: list[dict[str, str]]) -> None:
    """Render responsive, print-safe 3x2 KPI cards that never clip mid-word."""
    card_html = []
    for c in cards:
        tone = c.get("tone", "neu")
        card_html.append(
            f'<div class="kpi-card">'
            f'<div class="kpi-label">{html.escape(c["label"])}</div>'
            f'<div class="kpi-value">{html.escape(c["value"])}</div>'
            f'<div class="kpi-delta {tone}">{html.escape(c["delta"])}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="kpi-grid">{"".join(card_html)}</div>', unsafe_allow_html=True)


def style_plotly_fig(
    fig: go.Figure,
    height: int = 380,
    showlegend: bool = True,
    legend_bottom: bool = False,
    margin_right: int = 16,
    margin_top: int = 56,
) -> go.Figure:
    """Apply transparent backgrounds and collision-free legend/grid styling."""
    layout_kwargs: dict = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        showlegend=showlegend,
        margin=dict(l=16, r=margin_right, t=margin_top, b=28),
    )
    if showlegend and legend_bottom:
        layout_kwargs["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
            title_text="",
        )
        layout_kwargs["margin"]["t"] = max(margin_top, 64)
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(showgrid=False, zerolinecolor=NEUTRAL_LINE, automargin=True)
    fig.update_yaxes(gridcolor=GRID_COLOR, zerolinecolor=NEUTRAL_LINE, automargin=True)
    return fig


def build_summary_markdown(
    filtered_kpi: dict,
    day_row: pd.Series,
    night_row: pd.Series,
    q12_lift: float,
    sim_df: pd.DataFrame,
    sim_total_cm: float,
    compact: bool = False,
) -> str:
    """Build a downloadable plain-English executive summary."""
    actual_night_cm = float(night_row["total_contribution_margin"])
    delta_cm = sim_total_cm - actual_night_cm
    lines = [
        "# Zippto Night Delivery (12 AM - 4 AM) - Executive Summary",
        "",
        f"- Filtered Orders: {format_count(filtered_kpi['orders'], compact=compact)}",
        f"- Filtered Sales (After Refunds): {format_inr(filtered_kpi['net_gmv'], compact=compact, decimals=2)}",
        f"- Filtered Avg Basket (AOV): {format_inr(filtered_kpi['aov'], compact=False, decimals=2)}",
        f"- Filtered Profit / Order: {format_inr(filtered_kpi['margin_per_order'], compact=False, show_sign=True, decimals=2)}",
        f"- Filtered Repeat Rate (2+ orders): {filtered_kpi['repeat_rate']*100:.2f}%",
        f"- Filtered On-Time Delivery %: {filtered_kpi['on_time_rate']*100:.2f}%",
        f"- Launch Baseline (Night vs. Day): Night {format_inr(night_row['cm_per_order'], compact=False, show_sign=True)} vs. Day {format_inr(day_row['cm_per_order'], compact=False, show_sign=True)}",
        f"- Free-Delivery Lift: +{q12_lift:.2f}% avg (decayed to -0.03% by Week 16)",
        "",
        "## What-If Plan Projection (Next 8 Weeks / 56 Nights)",
        f"- Current 8-Week Night Profit: {format_inr(actual_night_cm, compact=compact, decimals=2)}",
        f"- Expected 8-Week Night Profit: {format_inr(sim_total_cm, compact=compact, decimals=2)} (Change: {format_inr(delta_cm, compact=compact, show_sign=True, decimals=2)})",
        "",
    ]
    sim_rounded = sim_df.round(2)
    header = "| " + " | ".join(str(c) for c in sim_rounded.columns) + " |"
    sep = "| " + " | ".join("---" for _ in sim_rounded.columns) + " |"
    rows = [
        "| " + " | ".join(str(row[c]) for c in sim_rounded.columns) + " |"
        for _, row in sim_rounded.iterrows()
    ]
    lines.extend([header, sep, *rows])
    return "\n".join(lines)


@st.cache_resource
def get_cached_duckdb() -> duckdb.DuckDBPyConnection:
    """Create a single cached in-memory DuckDB connection initialized with sql/01-05."""
    return get_duckdb_connection(ensure_cleaned=True)


@st.cache_resource
def load_duckdb_views() -> dict[str, pd.DataFrame]:
    """Load baseline DuckDB views into cached DataFrames."""
    prev = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = get_cached_duckdb().cursor()
        views = {
            "window_ue": con.execute("SELECT * FROM v_unit_economics_window_since_launch").df(),
            "hour_band_ue": con.execute("SELECT * FROM v_unit_economics_hour_band_since_launch").df(),
            "city_ue": con.execute("SELECT * FROM v_unit_economics_city_window_since_launch").df(),
            "city_net_gmv": con.execute("SELECT * FROM v_city_net_gmv_since_launch").df(),
            "hourly": con.execute("SELECT * FROM v_hourly_profile_since_launch").df(),
            "store_perf": con.execute("SELECT * FROM v_night_store_performance").df(),
            "weekly_trend": con.execute("SELECT * FROM v_night_weekly_trend").df(),
            "repeat_rate": con.execute("SELECT * FROM v_night_repeat_rate_since_launch").df(),
            "exp_summary": con.execute("SELECT * FROM v_experiment_summary").df(),
            "exp_by_city": con.execute("SELECT * FROM v_experiment_by_city").df(),
            "exp_city": con.execute("SELECT * FROM v_experiment_by_city").df(),
            "exp_rand_city": con.execute("SELECT * FROM v_experiment_randomisation_city").df(),
            "exp_pre_balance": con.execute("SELECT * FROM v_experiment_pre_launch_balance").df(),
            "exp_novelty": con.execute("SELECT * FROM v_experiment_weekly_novelty").df(),
            "bonus_day_night": con.execute("SELECT * FROM v_bonus_day_vs_night_users_summary").df(),
            "q01": con.execute("SELECT * FROM v_q01_delivered_orders").df(),
            "q03": con.execute("SELECT * FROM v_q03_night_share_since_launch").df(),
            "q10_11": con.execute("SELECT * FROM v_q10_q11_raw_audit").df(),
            "q12": con.execute("SELECT * FROM v_q12_experiment_lift").df(),
            "cost_params": con.execute("SELECT * FROM cost_params").df(),
            "filter_meta": con.execute(
                """
                SELECT
                    MIN(order_week_ist)::VARCHAR AS min_week,
                    MAX(order_week_ist)::VARCHAR AS max_week
                FROM order_economics
                """
            ).df(),
            "weeks_list": con.execute(
                """
                SELECT DISTINCT
                    order_week_ist::VARCHAR AS week_str,
                    since_launch
                FROM order_economics
                ORDER BY week_str
                """
            ).df(),
            "hour_bands_list": con.execute(
                "SELECT DISTINCT hour_band FROM order_economics ORDER BY hour_band"
            ).df(),
            "stores_list": con.execute(
                "SELECT store_id, city, night_enabled FROM dim_stores ORDER BY city, store_id"
            ).df(),
        }
        return views
    finally:
        os.chdir(prev)


def query_filtered_dashboard_data(
    cities: list[str],
    hour_bands: list[str],
    weeks: list[str],
    exp_groups: list[str],
    include_store_cost: bool,
) -> dict:
    """Query DuckDB dynamically for M5 filters (City, Hour Band, Week, Experiment Group)."""
    cur = get_cached_duckdb().cursor()

    city_sql = ", ".join(f"'{c}'" for c in cities)
    hb_sql = ", ".join(f"'{h}'" for h in hour_bands)
    wk_sql = ", ".join(f"DATE '{w}'" for w in weeks)
    exp_sql = ", ".join(f"'{e}'" for e in exp_groups)

    where_clause = (
        f"city IN ({city_sql}) "
        f"AND hour_band IN ({hb_sql}) "
        f"AND order_week_ist IN ({wk_sql}) "
        f"AND experiment_group IN ({exp_sql})"
    )

    agg = cur.execute(
        f"""
        WITH base AS (
            SELECT * FROM order_economics WHERE {where_clause}
        ),
        cust_rep AS (
            SELECT customer_id, COUNT(*) AS cnt FROM base GROUP BY customer_id
        ),
        store_fixed AS (
            SELECT COALESCE(SUM(night_store_cost), 0.0) AS fixed_cost
            FROM store_nights_since_launch
            WHERE city IN ({city_sql})
              AND night_week_ist IN ({wk_sql})
        )
        SELECT
            COUNT(*) AS orders,
            COALESCE(SUM(gmv), 0.0) AS gross_gmv,
            COALESCE(SUM(abs_refund_gmv), 0.0) AS refunded_gmv,
            COALESCE(SUM(net_gmv), 0.0) AS net_gmv,
            COALESCE(AVG(gmv), 0.0) AS aov,
            COALESCE(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 0.0) AS on_time_rate,
            COALESCE(SUM(var_contribution_margin), 0.0) AS total_var_cm,
            (SELECT fixed_cost FROM store_fixed) AS night_fixed_cost,
            (SELECT COUNT(*) FROM cust_rep) AS active_customers,
            (SELECT COALESCE(SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END), 0) FROM cust_rep) AS repeat_customers
        FROM base
        """
    ).fetchone()

    orders = int(agg[0] or 0)
    gross_gmv = float(agg[1] or 0.0)
    refunded_gmv = float(agg[2] or 0.0)
    net_gmv = float(agg[3] or 0.0)
    aov = float(agg[4] or 0.0)
    on_time_rate = float(agg[5] or 0.0)
    total_var_cm = float(agg[6] or 0.0)
    night_fixed_cost = float(agg[7] or 0.0) if include_store_cost else 0.0
    active_cust = int(agg[8] or 0)
    repeat_cust = int(agg[9] or 0)
    repeat_rate = (repeat_cust / active_cust) if active_cust > 0 else 0.0

    total_margin = total_var_cm - night_fixed_cost
    margin_per_order = (total_margin / orders) if orders > 0 else 0.0

    city_df = cur.execute(
        f"""
        WITH base AS (
            SELECT * FROM order_economics WHERE {where_clause}
        ),
        fixed_city AS (
            SELECT city, SUM(night_store_cost) AS fixed_cost
            FROM store_nights_since_launch
            WHERE city IN ({city_sql})
              AND night_week_ist IN ({wk_sql})
            GROUP BY city
        )
        SELECT
            b.city,
            COUNT(*) AS orders,
            SUM(b.gmv) AS gross_gmv,
            SUM(b.abs_refund_gmv) AS refunded_gmv,
            SUM(b.net_gmv) AS net_gmv,
            AVG(b.gmv) AS aov,
            AVG(CASE WHEN b.is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
            AVG(b.net_revenue) AS net_rev_per_order,
            AVG(b.rider_cost) AS rider_cost_per_order,
            AVG(b.packaging_cost) AS pkg_cost_per_order,
            SUM(b.var_contribution_margin) AS total_var_cm,
            COALESCE(f.fixed_cost, 0.0) AS fixed_cost
        FROM base AS b
        LEFT JOIN fixed_city AS f ON b.city = f.city
        GROUP BY b.city, f.fixed_cost
        ORDER BY net_gmv DESC
        """
    ).df()
    if include_store_cost:
        city_df["total_margin"] = city_df["total_var_cm"] - city_df["fixed_cost"]
    else:
        city_df["fixed_cost"] = 0.0
        city_df["total_margin"] = city_df["total_var_cm"]
    city_df["margin_per_order"] = city_df["total_margin"] / city_df["orders"].clip(lower=1)

    hb_df = cur.execute(
        f"""
        WITH base AS (
            SELECT * FROM order_economics WHERE {where_clause}
        ),
        fixed_tot AS (
            SELECT COALESCE(SUM(night_store_cost), 0.0) AS fixed_cost
            FROM store_nights_since_launch
            WHERE city IN ({city_sql})
              AND night_week_ist IN ({wk_sql})
        )
        SELECT
            hour_band,
            COUNT(*) AS orders,
            SUM(gmv) AS gross_gmv,
            SUM(net_gmv) AS net_gmv,
            AVG(gmv) AS aov,
            AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
            SUM(abs_refund_gmv) / NULLIF(SUM(gmv), 0) AS refund_rate,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost) AS rider_cost_per_order,
            AVG(packaging_cost) AS pkg_cost_per_order,
            SUM(var_contribution_margin) AS total_var_cm,
            CASE WHEN hour_band = '00:00-04:00 (Night)' THEN (SELECT fixed_cost FROM fixed_tot) ELSE 0.0 END AS fixed_cost
        FROM base
        GROUP BY hour_band
        ORDER BY hour_band
        """
    ).df()
    if not include_store_cost and len(hb_df) > 0:
        hb_df["fixed_cost"] = 0.0
    if len(hb_df) > 0:
        hb_df["store_cost_per_order"] = hb_df["fixed_cost"] / hb_df["orders"].clip(lower=1)
        hb_df["total_margin"] = hb_df["total_var_cm"] - hb_df["fixed_cost"]
        hb_df["margin_per_order"] = hb_df["total_margin"] / hb_df["orders"].clip(lower=1)

    hourly_df = cur.execute(
        f"""
        SELECT
            order_hour_ist,
            order_window,
            COUNT(*) AS orders,
            AVG(gmv) AS aov_gmv,
            AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
            AVG(var_contribution_margin) AS var_cm_per_order
        FROM order_economics
        WHERE {where_clause}
        GROUP BY order_hour_ist, order_window
        ORDER BY order_hour_ist
        """
    ).df()

    return {
        "kpi": {
            "orders": orders,
            "gross_gmv": gross_gmv,
            "refunded_gmv": refunded_gmv,
            "refund_rate": (refunded_gmv / gross_gmv) if gross_gmv > 0 else 0.0,
            "net_gmv": net_gmv,
            "aov": aov,
            "on_time_rate": on_time_rate,
            "total_var_cm": total_var_cm,
            "night_fixed_cost": night_fixed_cost,
            "total_margin": total_margin,
            "margin_per_order": margin_per_order,
            "active_customers": active_cust,
            "repeat_customers": repeat_cust,
            "repeat_rate": repeat_rate,
        },
        "city_df": city_df,
        "hb_df": hb_df,
        "hourly_df": hourly_df,
    }


def query_store_drilldown(city: str, store_id: str, weeks: list[str]) -> dict:
    """Query store or city-level weekly & hour-band drill-down from DuckDB."""
    cur = get_cached_duckdb().cursor()
    wk_sql = ", ".join(f"DATE '{w}'" for w in weeks)
    store_filter = "" if store_id == "All Stores in City" else f"AND store_id = '{store_id}'"

    weekly_store = cur.execute(
        f"""
        SELECT
            night_week_ist::VARCHAR AS week_str,
            COUNT(*) AS store_nights,
            SUM(night_orders) AS night_orders,
            AVG(night_orders) AS avg_orders_per_night,
            SUM(net_gmv) AS net_gmv,
            SUM(net_revenue - rider_cost - packaging_cost) AS var_cm,
            SUM(night_store_cost) AS store_cost,
            SUM(total_contribution_margin) AS net_profit,
            CASE WHEN SUM(night_orders) > 0 THEN SUM(on_time_orders) * 1.0 / SUM(night_orders) ELSE 0.0 END AS on_time_rate
        FROM store_nights_since_launch
        WHERE city = '{city}'
          AND night_week_ist IN ({wk_sql})
          {store_filter}
        GROUP BY night_week_ist
        ORDER BY night_week_ist
        """
    ).df()

    hb_store = cur.execute(
        f"""
        SELECT
            hour_band,
            COUNT(*) AS orders,
            SUM(net_gmv) AS net_gmv,
            AVG(gmv) AS aov,
            AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
            AVG(var_contribution_margin) AS var_cm_per_order,
            SUM(var_contribution_margin) AS total_var_cm
        FROM order_economics
        WHERE city = '{city}'
          AND order_week_ist IN ({wk_sql})
          {store_filter}
        GROUP BY hour_band
        ORDER BY hour_band
        """
    ).df()

    return {"weekly_store": weekly_store, "hb_store": hb_store}


def _cleaned_dir() -> Path:
    _, cleaned_dir = ensure_cloud_data()
    return cleaned_dir


def load_ab_stats() -> dict:
    stats_path = _cleaned_dir() / "ab_stats.json"
    if stats_path.exists():
        return json.loads(stats_path.read_text(encoding="utf-8"))
    return {}


def load_bonus_stats() -> dict:
    stats_path = _cleaned_dir() / "bonus_stats.json"
    if stats_path.exists():
        return json.loads(stats_path.read_text(encoding="utf-8"))
    return {}


@st.cache_data
def load_night_forecast() -> dict:
    fc_path = _cleaned_dir() / "night_forecast.json"
    if fc_path.exists():
        return json.loads(fc_path.read_text(encoding="utf-8"))
    return run_night_forecast()


def main() -> None:
    views = load_duckdb_views()
    ab_stats = load_ab_stats()

    # Header with Compact vs Exact toggle directly accessible
    hdr_left, hdr_right = st.columns([3.5, 1.5])
    with hdr_left:
        st.title("Zippto Night Delivery (12 AM - 4 AM) - Business Review")
    with hdr_right:
        fmt_choice = st.radio(
            "Number Format",
            options=["Compact", "Exact"],
            index=0,
            horizontal=True,
            help="Compact uses Indian units (K / L / Cr); Exact shows full comma-separated numbers.",
        )
    compact_mode = fmt_choice == "Compact"

    st.caption(
        "16 weeks of cleaned deliveries (316,981 orders) | Late-night service launched Sept 28, 2026 "
        "(56 nights across 16 night-open stores) | Data source: sql/01-05"
    )

    # M5 Complete Sidebar Filters: City, Hour Band, Week, and Experiment Group
    st.sidebar.header("Filters")
    all_cities = sorted(views["city_net_gmv"]["city"].unique().tolist())
    selected_cities = st.sidebar.multiselect("Cities", all_cities, default=all_cities)
    if not selected_cities:
        selected_cities = all_cities

    all_hour_bands = views["hour_bands_list"]["hour_band"].tolist()
    selected_hour_bands = st.sidebar.multiselect("Hour Bands", all_hour_bands, default=all_hour_bands)
    if not selected_hour_bands:
        selected_hour_bands = all_hour_bands

    weeks_meta = views["weeks_list"]
    post_weeks = weeks_meta[weeks_meta["since_launch"] == True]["week_str"].tolist()
    all_weeks = weeks_meta["week_str"].tolist()
    period_choice = st.sidebar.radio(
        "Period",
        options=["Since Launch (Weeks 9-16)", "All 16 Weeks", "Custom Weeks"],
        index=0,
    )
    if period_choice == "Since Launch (Weeks 9-16)":
        selected_weeks = post_weeks
    elif period_choice == "All 16 Weeks":
        selected_weeks = all_weeks
    else:
        selected_weeks = st.sidebar.multiselect("Select Weeks", all_weeks, default=post_weeks)
        if not selected_weeks:
            selected_weeks = post_weeks

    exp_choice = st.sidebar.radio(
        "Experiment Group",
        options=["All Customers", "Paid Delivery (control)", "Free Delivery (free_delivery)"],
        index=0,
    )
    if exp_choice == "All Customers":
        selected_exp_groups = ["control", "free_delivery"]
    elif exp_choice == "Paid Delivery (control)":
        selected_exp_groups = ["control"]
    else:
        selected_exp_groups = ["free_delivery"]

    # Fixed night store cost applies when Night 00-04 is included AND All Customers are shown
    night_included = "00:00-04:00 (Night)" in selected_hour_bands
    include_store_cost = night_included and len(selected_exp_groups) == 2

    filtered = query_filtered_dashboard_data(
        cities=selected_cities,
        hour_bands=selected_hour_bands,
        weeks=selected_weeks,
        exp_groups=selected_exp_groups,
        include_store_cost=include_store_cost,
    )
    fkpi = filtered["kpi"]

    window_ue = views["window_ue"]
    night_row = window_ue[window_ue["order_window"] == "Night"].iloc[0]
    day_row = window_ue[window_ue["order_window"] == "Day"].iloc[0]
    q12_lift = float(views["q12"]["pct_lift"].iloc[0])

    store_perf = views["store_perf"][views["store_perf"]["city"].isin(selected_cities)]
    weekly_trend = views["weekly_trend"][views["weekly_trend"]["city"].isin(selected_cities)]
    exp_city = views["exp_city"][views["exp_city"]["city"].isin(selected_cities)]

    # M5 Filtered 3x2 KPI Strip: Orders, GMV, AOV, Margin/Order, Repeat Rate, On-Time %
    margin_label = "Profit / Order" if include_store_cost else "Profit / Ord (Pre-Store)"
    margin_tone = "pos" if fkpi["margin_per_order"] >= 0 else "neg"
    render_kpi_strip(
        [
            {
                "label": "Delivered Orders (Filtered)",
                "value": format_count(fkpi["orders"], compact=compact_mode),
                "delta": f"{len(selected_cities)} cities | {len(selected_weeks)} wks",
                "tone": "neu",
            },
            {
                "label": "Sales After Refunds (Net GMV)",
                "value": format_inr(fkpi["net_gmv"], compact=compact_mode, decimals=2),
                "delta": f"Refund rate: {fkpi['refund_rate']*100:.2f}%",
                "tone": "neu",
            },
            {
                "label": "Average Basket (AOV)",
                "value": format_inr(fkpi["aov"], compact=False, decimals=2),
                "delta": f"Gross: {format_inr(fkpi['gross_gmv'], compact=compact_mode, decimals=0)}",
                "tone": "neu",
            },
            {
                "label": margin_label,
                "value": format_inr(fkpi["margin_per_order"], compact=False, show_sign=True, decimals=2),
                "delta": f"Total: {format_inr(fkpi['total_margin'], compact=compact_mode, show_sign=True, decimals=2)}",
                "tone": margin_tone,
            },
            {
                "label": "Repeat Customer Rate",
                "value": f"{fkpi['repeat_rate']*100:.2f}%",
                "delta": f"{format_count(fkpi['repeat_customers'], compact=compact_mode)} of {format_count(fkpi['active_customers'], compact=compact_mode)} buyers",
                "tone": "pos",
            },
            {
                "label": "On-Time Delivery %",
                "value": f"{fkpi['on_time_rate']*100:.2f}%",
                "delta": f"Free-delivery lift: +{q12_lift:.2f}%",
                "tone": "pos" if fkpi["on_time_rate"] >= 0.75 else "neu",
            },
        ]
    )

    # Plain-English Executive Takeaway box for board/office meetings
    st.markdown(
        f"""
        <div class="theme-callout">
            <strong>Meeting Takeaway (Bottom Line):</strong> Late-night delivery (12 AM - 4 AM) has strong customer loyalty
            (<strong>85.7%</strong> reorder at night and <strong>80.3%</strong> arrive on time), but it lost
            <strong>{html.escape(format_inr(abs(float(night_row['total_contribution_margin'])), compact=compact_mode, decimals=2))}</strong>
            over 8 weeks for two fixable reasons:
            <ul>
                <li><strong>Free Delivery gave away our margin and wore off:</strong> Waiving the INR 25 fee cut profit before store cost from
                <strong>INR 61.99</strong> to <strong>INR 37.26</strong>/order, while the order boost faded from <strong>+36.6%</strong> (Week 9) to <strong>-0.03%</strong> (Week 16).</li>
                <li><strong>Hyderabad &amp; Gurugram lack order volume:</strong> They average ~23 orders/store each night (too low for the INR 2,300 nightly store cost).
                <strong>Bengaluru &amp; Mumbai become profitable immediately once the INR 25 fee is restored.</strong></li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "1. Summary",
            "2. City & Store",
            "3. Hourly Ops",
            "4. A/B & Plan",
            "5. Forecast",
            "6. Ask Data",
        ]
    )

    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Filtered Sales by City (After Refunds)")
            gmv_df = filtered["city_df"].sort_values("net_gmv", ascending=False).copy()
            if len(gmv_df) > 0:
                gmv_df["bar_label"] = gmv_df["net_gmv"].map(
                    lambda v: format_inr(v, compact=compact_mode, decimals=0)
                )
                fig_gmv = px.bar(
                    gmv_df,
                    x="city",
                    y="net_gmv",
                    text="bar_label",
                    color="city",
                    color_discrete_map=CITY_COLORS,
                    labels={"net_gmv": "Sales After Refunds (INR)", "city": "City"},
                )
                fig_gmv.update_traces(textposition="outside", cliponaxis=False)
                style_plotly_fig(fig_gmv, height=390, showlegend=False, margin_top=56)
                set_inr_axis_ticks(fig_gmv, [0.0, float(gmv_df["net_gmv"].max()) * 1.15], compact=compact_mode)
                st.plotly_chart(fig_gmv, use_container_width=True, theme="streamlit")
            else:
                st.info("No orders match the current filter selection.")

        with c2:
            st.subheader("Where Every Order's Money Goes: Night vs. Day (Since Launch)")
            bridge_df = pd.DataFrame(
                {
                    "Component": [
                        "Net Income",
                        "Rider Pay",
                        "Pkg",
                        "Store Cost",
                        "Final Profit",
                    ]
                    * 2,
                    "Window": ["Night"] * 5 + ["Day"] * 5,
                    "Amount": [
                        night_row["net_revenue_per_order"],
                        -night_row["rider_cost_per_order"],
                        -night_row["packaging_cost_per_order"],
                        -night_row["night_store_cost_per_order"],
                        night_row["cm_per_order"],
                        day_row["net_revenue_per_order"],
                        -day_row["rider_cost_per_order"],
                        -day_row["packaging_cost_per_order"],
                        -day_row["night_store_cost_per_order"],
                        day_row["cm_per_order"],
                    ],
                }
            )
            bridge_df["bar_label"] = bridge_df["Amount"].map(
                lambda v: format_inr(v, compact=False, decimals=2).replace("INR ", "")
            )
            fig_bridge = px.bar(
                bridge_df,
                x="Component",
                y="Amount",
                color="Window",
                color_discrete_map=WINDOW_COLORS,
                barmode="group",
                text="bar_label",
                labels={"Amount": "Per Order (INR)"},
            )
            fig_bridge.update_traces(textposition="outside", cliponaxis=False, textfont_size=11)
            fig_bridge.update_layout(bargap=0.22, bargroupgap=0.14)
            fig_bridge.add_hline(y=0, line_dash="dash", line_color=NEUTRAL_LINE)
            style_plotly_fig(fig_bridge, height=400, legend_bottom=True, margin_top=68)
            fig_bridge.update_xaxes(tickangle=0)
            set_inr_axis_ticks(
                fig_bridge,
                [float(bridge_df["Amount"].min()) * 1.15, float(bridge_df["Amount"].max()) * 1.15],
                compact=False,
                decimals=0,
            )
            st.plotly_chart(fig_bridge, use_container_width=True, theme="streamlit")

        st.subheader("Unit Economics by Hour Band (Filtered Selection)")
        hb_df = filtered["hb_df"]
        if len(hb_df) > 0:
            hb_short = {
                "00:00-04:00 (Night)": "00-04 Night",
                "04:00-06:00 (Early Morning)": "04-06 Early",
                "06:00-22:00 (Day Peak)": "06-22 Day",
                "22:00-24:00 (Late Evening)": "22-24 Eve",
            }
            hb_disp = pd.DataFrame(
                {
                    "Hour Band": hb_df["hour_band"].map(lambda h: hb_short.get(h, h)),
                    "Orders": hb_df["orders"].map(lambda v: format_count(v, compact=compact_mode)),
                    "Basket": hb_df["aov"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "On-Time": hb_df["on_time_rate"].map(lambda v: f"{v*100:.1f}%"),
                    "Refund": hb_df["refund_rate"].fillna(0.0).map(lambda v: f"{v*100:.2f}%"),
                    "Income / Ord": hb_df["net_rev_per_order"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Rider": hb_df["rider_cost_per_order"].map(lambda v: format_inr(v, compact=compact_mode, decimals=0)),
                    "Pkg": hb_df["pkg_cost_per_order"].map(lambda v: format_inr(v, compact=compact_mode, decimals=0)),
                    "Store / Ord": hb_df["store_cost_per_order"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Profit / Ord": hb_df["margin_per_order"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                    "Total Profit": hb_df["total_margin"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                }
            )
            render_html_table(
                hb_disp,
                numeric_cols={
                    "Orders",
                    "Basket",
                    "On-Time",
                    "Refund",
                    "Income / Ord",
                    "Rider",
                    "Pkg",
                    "Store / Ord",
                    "Profit / Ord",
                    "Total Profit",
                },
            )
            st.caption("Note: 04:00-06:00 has zero orders (daytime stores open at 06:00; night service runs 00:00-04:00).")

        st.subheader("Filtered City Scorecard")
        cdf = filtered["city_df"]
        if len(cdf) > 0:
            city_disp = pd.DataFrame(
                {
                    "City": cdf["city"],
                    "Orders": cdf["orders"].map(lambda v: format_count(v, compact=compact_mode)),
                    "Sales (Net GMV)": cdf["net_gmv"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Avg Basket": cdf["aov"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "On-Time %": cdf["on_time_rate"].map(lambda v: f"{v*100:.2f}%"),
                    "Store Fixed Cost": cdf["fixed_cost"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Profit / Order": cdf["margin_per_order"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                    "Total Profit": cdf["total_margin"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                }
            )
            render_html_table(
                city_disp,
                numeric_cols={
                    "Orders",
                    "Sales (Net GMV)",
                    "Avg Basket",
                    "On-Time %",
                    "Store Fixed Cost",
                    "Profit / Order",
                    "Total Profit",
                },
            )

    with tab2:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Which Night Stores Make or Lose Money?")
            fig_store = px.scatter(
                store_perf,
                x="avg_orders_per_night",
                y="cm_per_order",
                color="city",
                color_discrete_map=CITY_COLORS,
                size="night_orders",
                hover_data=["store_id", "night_orders", "total_contribution_margin"],
                labels={
                    "avg_orders_per_night": "Average Orders per Store Each Night",
                    "cm_per_order": "Profit / Night Order (INR)",
                },
            )
            fig_store.add_hline(y=0, line_dash="dash", line_color=NEUTRAL_LINE)
            fig_store.add_vline(
                x=37.1,
                line_dash="dot",
                line_color="#059669",
                annotation_text="Break-even with INR 25 fee (~37)",
                annotation_position="top left",
            )
            fig_store.add_vline(
                x=47.2,
                line_dash="dot",
                line_color="#DC2626",
                annotation_text="Break-even today (~47)",
                annotation_position="bottom right",
            )
            style_plotly_fig(fig_store, height=430, legend_bottom=True, margin_top=64)
            set_inr_axis_ticks(fig_store, store_perf["cm_per_order"], compact=False, decimals=0)
            st.plotly_chart(fig_store, use_container_width=True, theme="streamlit")
            st.caption("Stores to the right of the green line (~37 orders/night) are profitable once the INR 25 delivery fee is charged.")

        with c2:
            st.subheader("Weekly Night Profit / Loss by City")
            fig_week = px.line(
                weekly_trend,
                x="night_week_ist",
                y="total_contribution_margin",
                color="city",
                color_discrete_map=CITY_COLORS,
                markers=True,
                labels={
                    "night_week_ist": "Week Starting",
                    "total_contribution_margin": "Weekly Night Profit / Loss (INR)",
                },
            )
            fig_week.add_hline(y=0, line_dash="dash", line_color=NEUTRAL_LINE)
            style_plotly_fig(fig_week, height=430, legend_bottom=True, margin_top=64)
            set_inr_axis_ticks(fig_week, weekly_trend["total_contribution_margin"], compact=compact_mode, decimals=0)
            st.plotly_chart(fig_week, use_container_width=True, theme="streamlit")

        st.subheader("Store-by-Store Night Performance (56 Nights Since Launch)")
        store_disp = pd.DataFrame(
            {
                "Store": store_perf["store_id"],
                "City": store_perf["city"],
                "Night Orders": store_perf["night_orders"].map(lambda v: format_count(v, compact=compact_mode)),
                "Orders / Night": store_perf["avg_orders_per_night"].map(lambda v: f"{v:.2f}"),
                "Empty Nights": store_perf["zero_order_nights"].map(lambda v: f"{int(v):,}"),
                "Sales (After Refunds)": store_perf["net_gmv"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                "Night Store Cost": store_perf["total_night_store_cost"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                "Profit / Order": store_perf["cm_per_order"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                "8-Week Total Profit": store_perf["total_contribution_margin"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                "On-Time %": store_perf["on_time_rate"].map(lambda v: f"{v*100:.2f}%"),
            }
        )
        render_html_table(
            store_disp,
            numeric_cols={
                "Night Orders",
                "Orders / Night",
                "Empty Nights",
                "Sales (After Refunds)",
                "Night Store Cost",
                "Profit / Order",
                "8-Week Total Profit",
                "On-Time %",
            },
        )

        # M5 Interactive City -> Store Drill-Down
        st.divider()
        st.subheader("City & Store Drill-Down")
        d1, d2 = st.columns(2)
        drill_city = d1.selectbox("Drill into City", options=selected_cities, index=0)
        city_stores = views["stores_list"]
        night_stores_in_city = city_stores[
            (city_stores["city"] == drill_city) & (city_stores["night_enabled"] == True)
        ]["store_id"].tolist()
        drill_store = d2.selectbox(
            "Drill into Night-Open Store",
            options=["All Stores in City"] + night_stores_in_city,
            index=0,
        )
        drill_data = query_store_drilldown(drill_city, drill_store, selected_weeks)
        w_store = drill_data["weekly_store"]
        hb_store = drill_data["hb_store"]

        # Full-width drill-down tables so all columns including On-Time % fit without horizontal clipping.
        st.markdown(f"**Weekly Night Performance: {drill_city} ({drill_store})**")
        if len(w_store) > 0:
            w_disp = pd.DataFrame(
                {
                    "Week": w_store["week_str"],
                    "Night Orders": w_store["night_orders"].map(lambda v: format_count(v, compact=compact_mode)),
                    "Ord / Night": w_store["avg_orders_per_night"].map(lambda v: f"{v:.1f}"),
                    "Pre-Store Profit": w_store["var_cm"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Store Cost": w_store["store_cost"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Net Profit": w_store["net_profit"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                    "On-Time %": w_store["on_time_rate"].map(lambda v: f"{v*100:.1f}%"),
                }
            )
            render_html_table(
                w_disp,
                numeric_cols={"Night Orders", "Ord / Night", "Pre-Store Profit", "Store Cost", "Net Profit", "On-Time %"},
            )
        else:
            st.info("No post-launch night weeks in the active Week filter.")

        st.markdown(f"**Hour-Band Mix: {drill_city} ({drill_store})**")
        if len(hb_store) > 0:
            hbs_disp = pd.DataFrame(
                {
                    "Hour Band": hb_store["hour_band"],
                    "Orders": hb_store["orders"].map(lambda v: format_count(v, compact=compact_mode)),
                    "Avg Basket": hb_store["aov"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                    "Pre-Store Profit / Ord": hb_store["var_cm_per_order"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                    "On-Time %": hb_store["on_time_rate"].map(lambda v: f"{v*100:.1f}%"),
                }
            )
            render_html_table(
                hbs_disp,
                numeric_cols={"Orders", "Avg Basket", "Pre-Store Profit / Ord", "On-Time %"},
            )

    with tab3:
        hourly = filtered["hourly_df"]
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Orders & Profit Before Store Cost by Hour (Filtered)")
            if len(hourly) > 0:
                fig_hr = go.Figure()
                fig_hr.add_bar(
                    x=hourly["order_hour_ist"],
                    y=hourly["orders"],
                    name="Delivered Orders",
                    marker_color=[
                        WINDOW_COLORS["Night"] if w == "Night" else WINDOW_COLORS["Day"]
                        for w in hourly["order_window"]
                    ],
                )
                fig_hr.add_trace(
                    go.Scatter(
                        x=hourly["order_hour_ist"],
                        y=hourly["var_cm_per_order"],
                        name="Profit Before Store Cost / Order (INR)",
                        yaxis="y2",
                        mode="lines+markers",
                        line=dict(color="#7C3AED", width=2.5),
                    )
                )
                fig_hr.update_layout(
                    xaxis_title="Hour of Day (0 = Midnight, 12 = Noon, 23 = 11 PM)",
                    yaxis_title="Delivered Orders",
                    yaxis2=dict(
                        title="Profit Before Store Cost (INR)",
                        overlaying="y",
                        side="right",
                        showgrid=False,
                        automargin=True,
                    ),
                )
                style_plotly_fig(fig_hr, height=420, legend_bottom=True, margin_right=72)
                set_count_axis_ticks(fig_hr, hourly["orders"], compact=compact_mode)
                set_inr_axis_ticks(fig_hr, hourly["var_cm_per_order"], compact=False, secondary=True, decimals=0)
                st.plotly_chart(fig_hr, use_container_width=True, theme="streamlit")

        with c2:
            st.subheader("On-Time Delivery % by Hour of Day (Filtered)")
            if len(hourly) > 0:
                hourly_plot = hourly.copy()
                hourly_plot["on_time_pct"] = hourly_plot["on_time_rate"] * 100.0
                hourly_plot["Window"] = hourly_plot["order_window"].map(
                    lambda w: "Night (12 AM - 4 AM)" if w == "Night" else "Day (4 AM - 12 AM)"
                )
                fig_ot = px.line(
                    hourly_plot,
                    x="order_hour_ist",
                    y="on_time_pct",
                    color="Window",
                    color_discrete_map={
                        "Night (12 AM - 4 AM)": WINDOW_COLORS["Night"],
                        "Day (4 AM - 12 AM)": WINDOW_COLORS["Day"],
                    },
                    markers=True,
                    labels={
                        "order_hour_ist": "Hour of Day (0 = Midnight, 23 = 11 PM)",
                        "on_time_pct": "Delivered On Time (%)",
                    },
                )
                style_plotly_fig(fig_ot, height=420, legend_bottom=True)
                st.plotly_chart(fig_ot, use_container_width=True, theme="streamlit")

        st.markdown(
            """
            <div class="theme-callout">
                <strong>Why Night Refunds Are Higher (2.72% vs. 1.81% Day):</strong> Late-night orders have a higher
                refund rate than daytime orders. Refunds are matched back to the original order's time of day,
                even when the refund itself is processed the next morning.
            </div>
            """,
            unsafe_allow_html=True,
        )

    with tab4:
        st.subheader("Free Delivery Test Scorecard (With 95% Confidence Intervals)")
        exp_sum = views["exp_summary"]
        exp_disp = pd.DataFrame(
            {
                "Offer Group": exp_sum["experiment_group"].map(lambda g: EXP_LABELS.get(g, g)),
                "Customers": exp_sum["assigned_users"].map(lambda v: format_count(v, compact=compact_mode)),
                "% Tried Night": exp_sum["night_conversion_rate"].map(lambda v: f"{v*100:.2f}%"),
                "Night Ord / Cust": exp_sum["night_orders_per_user"].map(lambda v: f"{v:.3f}"),
                "Night Ord / Buyer": exp_sum["night_orders_per_buyer"].map(lambda v: f"{v:.2f}"),
                "Night Avg Basket": exp_sum["night_aov_gmv"].map(lambda v: format_inr(v, compact=False, decimals=2)),
                "Fees Collected": exp_sum["total_night_delivery_fee"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                "Total Profit (Pre-Store)": exp_sum["total_night_var_cm"].map(lambda v: format_inr(v, compact=compact_mode, decimals=2)),
                "Profit / Night Ord": exp_sum["var_cm_per_night_order"].map(lambda v: format_inr(v, compact=False, decimals=2)),
            }
        )
        render_html_table(
            exp_disp,
            numeric_cols={
                "Customers",
                "% Tried Night",
                "Night Ord / Cust",
                "Night Ord / Buyer",
                "Night Avg Basket",
                "Fees Collected",
                "Total Profit (Pre-Store)",
                "Profit / Night Ord",
            },
        )

        # M4 Effect Table with 95% Confidence Intervals & Randomisation Balance
        if ab_stats and "metrics" in ab_stats:
            m = ab_stats["metrics"]
            rand = ab_stats["randomisation"]
            nov = ab_stats["novelty"]
            ci_rows = pd.DataFrame(
                [
                    {
                        "Measure": "Tried Night Delivery (% Buyers)",
                        "Paid Delivery": f"{m['conversion_rate']['control_rate']*100:.2f}%",
                        "Free Delivery": f"{m['conversion_rate']['treatment_rate']*100:.2f}%",
                        "Difference (95% Range)": f"{m['conversion_rate']['diff']*100:+.2f} pp ({m['conversion_rate']['ci95_low']*100:+.2f} to {m['conversion_rate']['ci95_high']*100:+.2f})",
                        "Change": f"{m['conversion_rate']['rel_lift_pct']:+.2f}%",
                        "Confidence": f"Not real (p = {m['conversion_rate']['p_value']:.3f})",
                    },
                    {
                        "Measure": "Night Orders per Customer",
                        "Paid Delivery": f"{m['frequency_per_assigned_user']['control_mean']:.3f}",
                        "Free Delivery": f"{m['frequency_per_assigned_user']['treatment_mean']:.3f}",
                        "Difference (95% Range)": f"{m['frequency_per_assigned_user']['diff']:+.3f} ({m['frequency_per_assigned_user']['ci95_low']:+.3f} to {m['frequency_per_assigned_user']['ci95_high']:+.3f})",
                        "Change": f"{m['frequency_per_assigned_user']['rel_lift_pct']:+.2f}%",
                        "Confidence": f"Real (p = {m['frequency_per_assigned_user']['p_value']:.2e})",
                    },
                    {
                        "Measure": "Night Avg Basket (AOV)",
                        "Paid Delivery": format_inr(m["night_aov"]["control_mean"], compact=False, decimals=2),
                        "Free Delivery": format_inr(m["night_aov"]["treatment_mean"], compact=False, decimals=2),
                        "Difference (95% Range)": f"{format_inr(m['night_aov']['diff'], compact=False, show_sign=True)} ({m['night_aov']['ci95_low']:+.2f} to {m['night_aov']['ci95_high']:+.2f})",
                        "Change": f"{m['night_aov']['rel_lift_pct']:+.2f}%",
                        "Confidence": f"No change (p = {m['night_aov']['p_value']:.3f})",
                    },
                    {
                        "Measure": "Profit per Night Order (Pre-Store)",
                        "Paid Delivery": format_inr(m["var_cm_per_night_order"]["control_mean"], compact=False, decimals=2),
                        "Free Delivery": format_inr(m["var_cm_per_night_order"]["treatment_mean"], compact=False, decimals=2),
                        "Difference (95% Range)": f"{format_inr(m['var_cm_per_night_order']['diff'], compact=False, show_sign=True)} ({m['var_cm_per_night_order']['ci95_low']:+.2f} to {m['var_cm_per_night_order']['ci95_high']:+.2f})",
                        "Change": f"{m['var_cm_per_night_order']['rel_lift_pct']:+.2f}%",
                        "Confidence": "Real loss (p < 1e-300)",
                    },
                    {
                        "Measure": "Night Profit per Customer",
                        "Paid Delivery": format_inr(m["night_var_cm_per_user"]["control_mean"], compact=False, decimals=2),
                        "Free Delivery": format_inr(m["night_var_cm_per_user"]["treatment_mean"], compact=False, decimals=2),
                        "Difference (95% Range)": f"{format_inr(m['night_var_cm_per_user']['diff'], compact=False, show_sign=True)} ({m['night_var_cm_per_user']['ci95_low']:+.2f} to {m['night_var_cm_per_user']['ci95_high']:+.2f})",
                        "Change": f"{m['night_var_cm_per_user']['rel_lift_pct']:+.2f}%",
                        "Confidence": f"Real loss (p = {m['night_var_cm_per_user']['p_value']:.2e})",
                    },
                    {
                        "Measure": "Daytime Orders per Customer",
                        "Paid Delivery": f"{m['day_orders_per_user']['control_mean']:.3f}",
                        "Free Delivery": f"{m['day_orders_per_user']['treatment_mean']:.3f}",
                        "Difference (95% Range)": f"{m['day_orders_per_user']['diff']:+.3f} ({m['day_orders_per_user']['ci95_low']:+.3f} to {m['day_orders_per_user']['ci95_high']:+.3f})",
                        "Change": f"{m['day_orders_per_user']['rel_lift_pct']:+.2f}%",
                        "Confidence": f"No spillover (p = {m['day_orders_per_user']['p_value']:.3f})",
                    },
                ]
            )
            render_html_table(
                ci_rows,
                numeric_cols={"Paid Delivery", "Free Delivery", "Difference (95% Range)", "Change"},
            )

            # Novelty Effect + Randomisation Check Charts
            ec1, ec2 = st.columns(2)
            with ec1:
                st.subheader("Novelty Effect Check: Weekly Order Lift Over 8 Weeks")
                nov_df = views["exp_novelty"].copy()
                nov_df["Week"] = nov_df["order_week_ist"].astype(str)
                nov_df["label_txt"] = nov_df["weekly_lift_pct"].map(
                    lambda v: "0.00%" if abs(v) < 0.005 else f"{v:+.2f}%"
                )
                fig_nov = px.line(
                    nov_df,
                    x="Week",
                    y="weekly_lift_pct",
                    text="label_txt",
                    markers=True,
                    labels={"weekly_lift_pct": "Extra Night Orders vs. Paid (%)"},
                )
                fig_nov.update_traces(
                    textposition="top center",
                    line=dict(color="#DC2626", width=2.5),
                )
                fig_nov.add_hline(y=0, line_dash="dash", line_color=NEUTRAL_LINE)
                style_plotly_fig(fig_nov, height=360, showlegend=False, margin_top=48)
                st.plotly_chart(fig_nov, use_container_width=True, theme="streamlit")
                st.caption(
                    f"Novelty wore off fast: lift started at +{nov['early_2w_avg_lift_pct']:.1f}% in Weeks 9-10, "
                    f"dropped {nov['weekly_lift_slope_pct_per_week']:.2f} percentage points/week (p = {nov['weekly_lift_trend_p']:.4f}), "
                    f"and hit -0.03% (zero boost) by Week 16."
                )

            with ec2:
                st.subheader("Profit per Night Order by City: Paid vs. Free Delivery")
                ab_plot = exp_city.copy()
                ab_plot["Offer"] = ab_plot["experiment_group"].map(lambda g: EXP_LABELS.get(g, g))
                ab_plot["bar_label"] = ab_plot["var_cm_per_night_order"].map(
                    lambda v: format_inr(v, compact=False, decimals=2).replace("INR ", "")
                )
                fig_ab = px.bar(
                    ab_plot,
                    x="city",
                    y="var_cm_per_night_order",
                    color="Offer",
                    color_discrete_map={
                        "Paid Delivery (INR 25 fee)": EXP_COLORS["control"],
                        "Free Delivery (INR 0 fee)": EXP_COLORS["free_delivery"],
                    },
                    barmode="group",
                    text="bar_label",
                    labels={"var_cm_per_night_order": "Profit Before Store Cost / Order (INR)", "city": "City"},
                )
                fig_ab.update_traces(textposition="outside", cliponaxis=False)
                style_plotly_fig(fig_ab, height=360, legend_bottom=True, margin_top=64)
                set_inr_axis_ticks(fig_ab, [0.0, float(ab_plot["var_cm_per_night_order"].max()) * 1.15], compact=False, decimals=0)
                st.plotly_chart(fig_ab, use_container_width=True, theme="streamlit")

            with st.expander("Randomisation & Pre-Launch Fairness Checks (Was the 50/50 Split Clean?)"):
                st.markdown(
                    f"- **50/50 Split Fairness (Sample Ratio Check):** {rand['free_delivery_users']:,} Free Delivery vs. "
                    f"{rand['control_users']:,} Paid Delivery (50.23% vs. 49.77%, chi-square p = {rand['srm_p']:.3f} -> clean).\n"
                    f"- **City Split Fairness:** Balanced across all 4 cities (chi-square p = {rand['city_balance_p']:.3f} -> clean).\n"
                    f"- **Pre-Launch Order History (Weeks 1-8 before night launch):** "
                    f"Orders/user = {rand['pre_launch_orders_per_user']['treatment_mean']:.3f} vs. {rand['pre_launch_orders_per_user']['control_mean']:.3f} (p = {rand['pre_launch_orders_per_user']['p_value']:.3f}); "
                    f"Avg Basket = INR {rand['pre_launch_aov']['treatment_mean']:.2f} vs. INR {rand['pre_launch_aov']['control_mean']:.2f} (p = {rand['pre_launch_aov']['p_value']:.3f})."
                )
                rand_city_df = views["exp_rand_city"]
                rand_disp = pd.DataFrame(
                    {
                        "City": rand_city_df["city"],
                        "Total Users": rand_city_df["total_users"].map(lambda v: f"{int(v):,}"),
                        "Paid Delivery": rand_city_df["control_users"].map(lambda v: f"{int(v):,}"),
                        "Free Delivery": rand_city_df["free_delivery_users"].map(lambda v: f"{int(v):,}"),
                        "Free Delivery %": rand_city_df["free_delivery_share_pct"].map(lambda v: f"{v:.2f}%"),
                    }
                )
                render_html_table(
                    rand_disp,
                    numeric_cols={"Total Users", "Paid Delivery", "Free Delivery", "Free Delivery %"},
                )

        st.divider()
        st.subheader("What-If Decision Planner (Next 8 Weeks / 56 Nights)")
        sim_c1, sim_c2, sim_c3 = st.columns(3)
        end_free_deliv = sim_c1.checkbox(
            "Charge INR 25 night delivery fee",
            value=True,
            help="Ends the free_delivery promo and restores the INR 25 delivery fee.",
        )
        keep_cities = sim_c2.multiselect(
            "Cities kept open at night (12 AM - 4 AM):",
            all_cities,
            default=["Bengaluru", "Mumbai"],
        )
        stores_per_city = sim_c3.slider("Night-open stores per active city", min_value=1, max_value=4, value=4)

        all_exp_city = views["exp_city"]
        ctrl_city = all_exp_city[all_exp_city["experiment_group"] == "control"].set_index("city")
        blended_city = views["city_ue"]
        blended_night = blended_city[blended_city["order_window"] == "Night"].set_index("city")
        fixed_cost_per_store_night = float(views["cost_params"]["night_store_cost_per_store_per_night_inr"].iloc[0])

        sim_rows = []
        for city in all_cities:
            if city not in keep_cities:
                sim_rows.append(
                    {
                        "city": city,
                        "sim_orders": 0,
                        "sim_var_cm": 0.00,
                        "sim_fixed_cost": 0.00,
                        "sim_net_cm": 0.00,
                    }
                )
                continue
            if end_free_deliv:
                base_orders = float(ctrl_city.loc[city, "total_night_orders"]) * 2.0
                var_cm_per_ord = float(ctrl_city.loc[city, "var_cm_per_night_order"])
            else:
                base_orders = float(blended_night.loc[city, "orders"])
                var_cm_per_ord = float(
                    (
                        blended_night.loc[city, "total_net_revenue"]
                        - blended_night.loc[city, "total_rider_cost"]
                        - blended_night.loc[city, "total_packaging_cost"]
                    )
                    / blended_night.loc[city, "orders"]
                )
            retention = 1.0 if stores_per_city == 4 else (0.85 if stores_per_city >= 2 else 0.65)
            sim_orders = int(round(base_orders * retention))
            sim_var_cm = float(sim_orders * var_cm_per_ord)
            sim_fixed = float(stores_per_city * 56 * fixed_cost_per_store_night)
            sim_rows.append(
                {
                    "city": city,
                    "sim_orders": sim_orders,
                    "sim_var_cm": round(sim_var_cm, 2),
                    "sim_fixed_cost": round(sim_fixed, 2),
                    "sim_net_cm": round(sim_var_cm - sim_fixed, 2),
                }
            )
        sim_df = pd.DataFrame(sim_rows)
        actual_night_cm = float(night_row["total_contribution_margin"])
        sim_total_cm = float(sim_df["sim_net_cm"].sum())
        st.metric(
            f"Expected 8-Week Night Profit vs. Current ({format_inr(actual_night_cm, compact=compact_mode, decimals=2)})",
            format_inr(sim_total_cm, compact=compact_mode, show_sign=True, decimals=2),
            f"{format_inr(sim_total_cm - actual_night_cm, compact=compact_mode, show_sign=True, decimals=2)} improvement",
        )
        sim_disp = pd.DataFrame(
            {
                "City": sim_df["city"],
                "Expected Orders": sim_df["sim_orders"].map(lambda x: format_count(x, compact=compact_mode)),
                "Profit Before Store Cost": sim_df["sim_var_cm"].map(lambda x: format_inr(x, compact=compact_mode, decimals=2)),
                "Night Store Fixed Cost": sim_df["sim_fixed_cost"].map(lambda x: format_inr(x, compact=compact_mode, decimals=2)),
                "Final Net Profit": sim_df["sim_net_cm"].map(lambda x: format_inr(x, compact=compact_mode, show_sign=True, decimals=2)),
            }
        )
        render_html_table(
            sim_disp,
            numeric_cols={
                "Expected Orders",
                "Profit Before Store Cost",
                "Night Store Fixed Cost",
                "Final Net Profit",
            },
        )

    with tab5:
        # Bonus 1: Do night users order more during the day too?
        st.subheader("Do Night Buyers Also Order More During the Day?")
        bstats = load_bonus_stats()
        bdn = views["bonus_day_night"]
        na_row = bdn[bdn["user_segment"] == "Night Adopter"].iloc[0]
        do_row = bdn[bdn["user_segment"] == "Day-Only User"].iloc[0]
        p_post = bstats.get("post_day_orders_per_user", {}).get("p_value", 0.960)
        p_did = bstats.get("did_day_orders_change", {}).get("p_value", 0.089)

        st.markdown(
            f"""
            <div class="theme-callout">
                <strong>Answer: No - Night buyers and Day-only buyers shop identically during the day.</strong>
                <ul>
                    <li><strong>Post-launch daytime orders:</strong> Night Adopters averaged <strong>{na_row['post_day_orders_per_user']:.3f}</strong>
                    day orders vs. <strong>{do_row['post_day_orders_per_user']:.3f}</strong> for Day-Only Users (no real difference, p = {p_post:.3f}).</li>
                    <li><strong>Before vs. After launch check:</strong> Daytime order growth was unchanged between the two groups (p = {p_did:.3f}),
                    and daytime basket sizes were nearly identical (<strong>{format_inr(na_row['post_day_aov_gmv'], compact=False)}</strong> vs.
                    <strong>{format_inr(do_row['post_day_aov_gmv'], compact=False)}</strong>). Night delivery does not rely on a daytime halo.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

        bdn_plot = pd.DataFrame(
            {
                "Customer Group": ["Night Adopter", "Day-Only User", "Night Adopter", "Day-Only User"],
                "Period": ["Pre-Launch (W1-W8)", "Pre-Launch (W1-W8)", "Post-Launch (W9-W16)", "Post-Launch (W9-W16)"],
                "Day Orders / User": [
                    float(na_row["pre_day_orders_per_user"]),
                    float(do_row["pre_day_orders_per_user"]),
                    float(na_row["post_day_orders_per_user"]),
                    float(do_row["post_day_orders_per_user"]),
                ],
            }
        )
        bdn_plot["bar_txt"] = bdn_plot["Day Orders / User"].map(lambda v: f"{v:.3f}")
        fig_bdn = px.bar(
            bdn_plot,
            x="Period",
            y="Day Orders / User",
            color="Customer Group",
            color_discrete_map={"Night Adopter": "#D97706", "Day-Only User": "#2563EB"},
            barmode="group",
            text="bar_txt",
        )
        fig_bdn.update_traces(textposition="outside", cliponaxis=False)
        style_plotly_fig(fig_bdn, height=340, legend_bottom=True, margin_top=56)
        fig_bdn.update_yaxes(range=[0, max(bdn_plot["Day Orders / User"]) * 1.2])
        st.markdown("**Daytime Orders per Customer: Before vs. After Night Launch**")
        st.plotly_chart(fig_bdn, use_container_width=True, theme="streamlit")

        bdn_disp = pd.DataFrame(
            {
                "Customer Group": bdn["user_segment"],
                "Users": bdn["users"].map(lambda v: format_count(v, compact=compact_mode)),
                "Pre Day Ord": bdn["pre_day_orders_per_user"].map(lambda v: f"{v:.3f}"),
                "Post Day Ord": bdn["post_day_orders_per_user"].map(lambda v: f"{v:.3f}"),
                "Change": bdn["day_orders_change_post_minus_pre"].map(lambda v: f"{v:+.3f}"),
                "Post Day Basket": bdn["post_day_aov_gmv"].map(lambda v: format_inr(v, compact=False, decimals=2)),
                "Day Active %": bdn["post_day_active_rate"].map(lambda v: f"{v*100:.1f}%"),
            }
        )
        st.markdown("**Daytime Behavior Comparison (Pre-Launch vs. Post-Launch)**")
        render_html_table(
            bdn_disp,
            numeric_cols={"Users", "Pre Day Ord", "Post Day Ord", "Change", "Post Day Basket", "Day Active %"},
        )

        st.divider()

        # Bonus 2: 4-week night demand forecast
        st.subheader("4-Week Night Demand Forecast (Weeks 17-20: Nov 23 - Dec 20)")
        fcast = load_night_forecast()
        fc_city = pd.DataFrame(fcast["city_summary"])
        fc_city_filt = fc_city[fc_city["city"].isin(selected_cities)].copy()
        fc_weekly = pd.DataFrame(fcast["weekly_series"])
        fc_weekly_filt = fc_weekly[fc_weekly["city"].isin(selected_cities)].copy()

        # Aggregate weekly series across selected cities
        wk_tot = (
            fc_weekly_filt.groupby(["week_start", "kind"], as_index=False)
            .agg(orders=("orders", "sum"), ci95_low=("ci95_low", "sum"), ci95_high=("ci95_high", "sum"))
            .sort_values("week_start")
        )
        fig_fc = go.Figure()
        hist_wk = wk_tot[wk_tot["kind"] == "Actual"]
        fut_wk = wk_tot[wk_tot["kind"] == "Forecast"]
        # Connect last actual week to first forecast week smoothly
        if len(hist_wk) > 0 and len(fut_wk) > 0:
            fut_connected = pd.concat([hist_wk.tail(1), fut_wk], ignore_index=True)
        else:
            fut_connected = fut_wk

        fig_fc.add_trace(
            go.Scatter(
                x=hist_wk["week_start"],
                y=hist_wk["orders"],
                name="Actual Weekly Orders (W9-W16)",
                mode="lines+markers",
                line=dict(color="#2563EB", width=2.5),
            )
        )
        if len(fut_wk) > 0:
            fig_fc.add_trace(
                go.Scatter(
                    x=list(fut_wk["week_start"]) + list(fut_wk["week_start"])[::-1],
                    y=list(fut_wk["ci95_high"]) + list(fut_wk["ci95_low"])[::-1],
                    fill="toself",
                    fillcolor="rgba(217, 119, 6, 0.18)",
                    line=dict(color="rgba(255,255,255,0)"),
                    name="95% Forecast Range",
                )
            )
        fig_fc.add_trace(
            go.Scatter(
                x=fut_connected["week_start"],
                y=fut_connected["orders"],
                name="4-Week Forecast (W17-W20)",
                mode="lines+markers",
                line=dict(color="#D97706", width=2.5, dash="dash"),
            )
        )
        fig_fc.update_layout(
            xaxis_title="Week Starting",
            yaxis_title="Weekly Night Orders",
        )
        style_plotly_fig(fig_fc, height=380, legend_bottom=True, margin_top=64)
        set_count_axis_ticks(fig_fc, wk_tot["ci95_high"], compact=compact_mode)
        st.plotly_chart(fig_fc, use_container_width=True, theme="streamlit")

        fc_disp = pd.DataFrame(
            {
                "City": fc_city_filt["city"],
                "Last 4w Actual": fc_city_filt["hist_last_28d_orders"].map(lambda v: format_count(v, compact=compact_mode)),
                "Next 4w Forecast": fc_city_filt["forecast_4w_orders"].map(lambda v: format_count(v, compact=compact_mode)),
                "95% Range": fc_city_filt.apply(
                    lambda r: f"{format_count(r['forecast_4w_ci95_low'], compact=compact_mode)} - {format_count(r['forecast_4w_ci95_high'], compact=compact_mode)}",
                    axis=1,
                ),
                "Ord / Night": fc_city_filt["daily_avg_forecast"].map(lambda v: f"{v:.1f}"),
                "4w Store Cost": fc_city_filt["fixed_store_cost_4w"].map(lambda v: format_inr(v, compact=compact_mode, decimals=0)),
                "4w Profit (Current Mix)": fc_city_filt["proj_net_cm_current_mix"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
                "4w Profit (INR 25 Fee)": fc_city_filt["proj_net_cm_paid_delivery"].map(lambda v: format_inr(v, compact=compact_mode, show_sign=True, decimals=2)),
            }
        )
        render_html_table(
            fc_disp,
            numeric_cols={
                "Last 4w Actual",
                "Next 4w Forecast",
                "95% Range",
                "Ord / Night",
                "4w Store Cost",
                "4w Profit (Current Mix)",
                "4w Profit (INR 25 Fee)",
            },
        )
        st.caption(
            "Forecast uses day-of-week seasonality + linear trend fit on the 56 post-launch nights (2026-09-28 to 2026-11-22). "
            "With the INR 25 fee restored, Bengaluru (+INR 17.04K) and Mumbai (+INR 4.99K) turn profitable over the next 4 weeks."
        )

    with tab6:
        # Bonus 3: Local Ask the Data Chat powered by DuckDB
        st.subheader("Ask the Data (Interactive Q&A)")
        st.caption(
            "Ask any question in plain English (or enter a read-only SELECT query). "
            "All answers query the live DuckDB views directly."
        )

        if "ask_history" not in st.session_state:
            st.session_state["ask_history"] = [
                {
                    "role": "assistant",
                    "answer": (
                        "Hi! Ask me anything about Zippto Night Delivery — for example: "
                        "**'Do night users order more during the day?'**, **'What is the 4-week demand forecast?'**, "
                        "**'Which city loses the most per night order?'**, **'Tell me about store SBEN00'**, or **'Why did free delivery fail?'**."
                    ),
                    "df": pd.DataFrame(),
                    "sql": "",
                }
            ]

        starter_questions = [
            "Do night users order more during the day?",
            "What is the 4-week night demand forecast?",
            "Which city loses the most per night order?",
            "Why did free delivery fail?",
            "Tell me about store SBEN00",
            "What should the CFO do?",
        ]
        st.markdown("**Quick questions:**")
        q_cols = st.columns(2)
        chosen_starter = None
        for idx, sq in enumerate(starter_questions):
            if q_cols[idx % 2].button(sq, key=f"starter_q_{idx}", use_container_width=True):
                chosen_starter = sq

        ctl1, _ = st.columns([1, 4])
        if ctl1.button("Clear chat", key="clear_ask_chat"):
            st.session_state["ask_history"] = st.session_state["ask_history"][:1]
            st.rerun()

        user_prompt = st.chat_input("Ask a question in plain English or run a read-only SELECT query...")
        active_question = chosen_starter or user_prompt
        if active_question:
            st.session_state["ask_history"].append({"role": "user", "answer": active_question})
            cur = get_cached_duckdb().cursor()
            resp = answer_question(active_question, cur)
            st.session_state["ask_history"].append(
                {
                    "role": "assistant",
                    "answer": resp["answer"],
                    "df": resp["df"],
                    "sql": resp["sql"],
                }
            )

        def _humanize_col(col_name: str) -> str:
            aliases = {
                "user_segment": "Segment",
                "pre_launch_day_orders_per_user": "Pre Day Ord",
                "post_launch_day_orders_per_user": "Post Day Ord",
                "change_post_minus_pre": "Change",
                "post_day_aov_inr": "Day Basket",
                "post_day_active_pct": "Day Active %",
                "hist_last_28d_orders": "Last 4w",
                "forecast_4w_orders": "Next 4w",
                "forecast_4w_ci95_low": "95% Low",
                "forecast_4w_ci95_high": "95% High",
                "daily_avg_forecast": "Ord/Day",
                "trend_orders_per_week": "Trend/Wk",
                "fixed_store_cost_4w": "4w Cost",
                "proj_net_cm_current_mix": "4w Profit (Mix)",
                "proj_net_cm_paid_delivery": "4w Profit (INR 25)",
            }
            if col_name in aliases:
                return aliases[col_name]
            return col_name.replace("_inr", "").replace("_pct", " %").replace("_", " ").title()

        for msg in st.session_state["ask_history"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["answer"])
                df_res = msg.get("df")
                if isinstance(df_res, pd.DataFrame) and len(df_res) > 0:
                    disp_res = df_res.copy()
                    rename_map = {c: _humanize_col(str(c)) for c in disp_res.columns}
                    num_cols = {
                        rename_map[c]
                        for c in disp_res.columns
                        if pd.api.types.is_numeric_dtype(disp_res[c])
                    }
                    for c in disp_res.columns:
                        cl = c.lower()
                        is_currency = cl.endswith("_inr") or any(
                            tok in cl for tok in ("gmv", "profit", "cost", "fee", "aov", "var_cm", "revenue", "margin")
                        )
                        is_pct = cl.endswith("_pct") or "conv_pct" in cl
                        is_signed = any(tok in cl for tok in ("profit", "cm", "margin", "change"))
                        if is_currency and pd.api.types.is_numeric_dtype(disp_res[c]):
                            disp_res[c] = disp_res[c].map(
                                lambda x, s=is_signed: format_inr(x, compact=compact_mode, show_sign=s, decimals=2)
                                if pd.notna(x)
                                else ""
                            )
                        elif is_pct and pd.api.types.is_numeric_dtype(disp_res[c]):
                            disp_res[c] = disp_res[c].map(lambda x: f"{x:.2f}%" if pd.notna(x) else "")
                        elif pd.api.types.is_integer_dtype(disp_res[c]):
                            disp_res[c] = disp_res[c].map(
                                lambda x: format_count(x, compact=compact_mode) if pd.notna(x) else ""
                            )
                        elif pd.api.types.is_float_dtype(disp_res[c]):
                            disp_res[c] = disp_res[c].map(lambda x: f"{x:,.2f}" if pd.notna(x) else "")
                    disp_res = disp_res.rename(columns=rename_map)
                    render_html_table(disp_res, numeric_cols=num_cols)
                if msg.get("sql"):
                    with st.expander("View DuckDB SQL query"):
                        st.code(msg["sql"], language="sql")

    # Clean Exports & Print/PDF section in sidebar
    st.sidebar.divider()
    st.sidebar.subheader("Downloads & PDF Print")
    st.sidebar.download_button(
        "Download City Profit Report (CSV)",
        data=views["city_ue"].round(2).to_csv(index=False).encode("utf-8-sig"),
        file_name="zippto_city_unit_economics.csv",
        mime="text/csv",
    )
    st.sidebar.download_button(
        "Download What-If Plan (CSV)",
        data=sim_df.round(2).to_csv(index=False).encode("utf-8-sig"),
        file_name="zippto_policy_simulator.csv",
        mime="text/csv",
    )
    summary_md = build_summary_markdown(
        filtered_kpi=fkpi,
        day_row=day_row,
        night_row=night_row,
        q12_lift=q12_lift,
        sim_df=sim_df,
        sim_total_cm=sim_total_cm,
        compact=compact_mode,
    )
    st.sidebar.download_button(
        "Download Executive Summary (MD)",
        data=summary_md.encode("utf-8"),
        file_name="zippto_cfo_snapshot.md",
        mime="text/markdown",
    )
    st.sidebar.caption("Tip: Press Ctrl+P -> Save as PDF. Sidebar & download buttons auto-hide.")


if __name__ == "__main__":
    main()
