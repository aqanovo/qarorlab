"""QarorLab — main Streamlit dashboard.

Run locally:
    streamlit run app/streamlit_app.py

Deploy:
    Push to GitHub, connect to Streamlit Community Cloud, select this file.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path when Streamlit runs from app/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.i18n import TRANSLATIONS, make_translator
from src.config import DB_PATH, TARGET_CURRENCIES
from src.data_pipeline.storage import FXStorage
from src.models.breakeven import BusinessInputs, BusinessStressTester
from src.models.deposit_loan import DepositComparator
from src.models.nasiya import NasiyaCalculator
from src.models.volatility import FXVolatilityModel, MonteCarloSimulator

# ---------- Page config ----------
st.set_page_config(
    page_title="QarorLab",
    page_icon="🇺🇿",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Language ----------
LANG_DISPLAY = {"en": "English", "uz": "O'zbekcha", "ru": "Русский"}
if "lang" not in st.session_state:
    st.session_state["lang"] = "en"

with st.sidebar:
    lang_pick = st.selectbox(
        "🌐 Language / Til / Язык",
        options=list(LANG_DISPLAY.keys()),
        format_func=lambda k: LANG_DISPLAY[k],
        index=list(LANG_DISPLAY.keys()).index(st.session_state["lang"]),
    )
    st.session_state["lang"] = lang_pick

t = make_translator(st.session_state["lang"])

# ---------- Header ----------
st.title(t("app_title"))
st.caption(t("app_tagline"))

# ---------- Storage (cached) ----------
@st.cache_resource
def get_storage() -> FXStorage:
    return FXStorage(db_path=DB_PATH)

storage = get_storage()

try:
    fx_df = storage.read_rates()
except Exception as exc:  # pragma: no cover
    st.error(f"Could not read FX database: {exc}")
    st.stop()

# ---------- Tabs ----------
tabs = st.tabs([
    f"📈 {t('nav_fx')}",
    f"🎲 {t('nav_forecast')}",
    f"🏦 {t('nav_deposit')}",
    f"🧾 {t('nav_nasiya')}",
    f"🏪 {t('nav_business')}",
    f"📊 {t('nav_macro')}",
])


# =====================================================================
# Tab 1 — FX Monitor
# =====================================================================
with tabs[0]:
    st.subheader(t("fx_header"))
    st.write(t("fx_subheader"))

    if fx_df.empty:
        st.warning(t("fx_no_data"))
    else:
        # Latest row per currency
        fx_df = fx_df.copy()
        fx_df["parsed_date"] = pd.to_datetime(
            fx_df["rate_date"], format="%d.%m.%Y", errors="coerce"
        )
        fx_df = fx_df.dropna(subset=["parsed_date"]).sort_values("parsed_date")

        latest = fx_df.groupby("ccy").tail(1).sort_values("ccy")
        table_view = latest[["ccy", "nominal", "rate", "rate_date"]].rename(columns={
            "ccy": t("fx_table_ccy"),
            "nominal": t("fx_table_nominal"),
            "rate": t("fx_table_rate"),
            "rate_date": t("fx_table_date"),
        })
        st.dataframe(table_view, use_container_width=True, hide_index=True)

        st.subheader(t("fx_chart_title"))
        fig = go.Figure()
        for ccy in TARGET_CURRENCIES:
            sub = fx_df[fx_df["ccy"] == ccy].sort_values("parsed_date")
            if sub.empty:
                continue
            effective = sub["rate"] / sub["nominal"]
            fig.add_trace(go.Scatter(
                x=sub["parsed_date"], y=effective, mode="lines+markers",
                name=ccy, line=dict(width=2),
            ))
        fig.update_layout(
            height=450,
            xaxis_title=t("fx_table_date"),
            yaxis_title=t("fx_table_rate"),
            hovermode="x unified",
            margin=dict(l=10, r=10, t=20, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)


# =====================================================================
# Tab 2 — Monte Carlo Forecast
# =====================================================================
with tabs[1]:
    st.subheader(t("mc_header"))

    if fx_df.empty:
        st.warning(t("fx_no_data"))
    else:
        col1, col2, col3 = st.columns(3)
        with col1:
            ccy_choice = st.selectbox(
                t("mc_ccy"),
                options=list(TARGET_CURRENCIES),
                index=list(TARGET_CURRENCIES).index("USD"),
                key="mc_ccy",
            )
        with col2:
            horizon = st.selectbox(
                t("mc_horizon"),
                options=[6, 12, 36],
                index=1,
                key="mc_horizon",
            )
        with col3:
            method_display = {
                t("mc_method_gbm"): "gbm",
                t("mc_method_bootstrap"): "bootstrap",
            }
            method_label = st.selectbox(
                t("mc_method"),
                options=list(method_display.keys()),
                index=1,
                key="mc_method",
            )
            method = method_display[method_label]

        n_paths = st.slider(t("mc_paths"), min_value=500, max_value=10_000, value=3_000, step=500)

        # Volatility summary
        vol_model = FXVolatilityModel(storage)
        try:
            summary = vol_model.summarize(ccy_choice)
            st.markdown(f"**{t('mc_vol_summary')}**")
            st.write(
                f"n_obs = {summary.n_obs} · "
                f"{summary.start_date} → {summary.end_date} · "
                f"annualized vol = {summary.annualized_volatility * 100:.2f}% · "
                f"annualized drift = {summary.annualized_drift * 100:.2f}%"
            )
        except Exception as exc:
            st.info(f"Volatility summary unavailable: {exc}")

        if st.button(t("mc_run"), type="primary"):
            with st.spinner("Running simulation..."):
                sim = MonteCarloSimulator(storage, seed=42)
                try:
                    result = sim.simulate(
                        ccy_choice, horizon_months=horizon,
                        n_paths=n_paths, method=method,
                    )
                    fan_df = sim.fan_chart_data(
                        ccy_choice, horizon_months=horizon,
                        n_paths=min(n_paths, 5_000), method=method,
                    )
                except Exception as exc:
                    st.error(f"Simulation failed: {exc}")
                    st.stop()

            st.markdown(f"**{t('mc_spot')}:** {result.spot_rate:,.2f} UZS")

            c1, c2, c3 = st.columns(3)
            c1.metric(t("mc_p05"), f"{result.percentiles['p05']:,.2f}")
            c2.metric(t("mc_p50"), f"{result.percentiles['p50']:,.2f}")
            c3.metric(t("mc_p95"), f"{result.percentiles['p95']:,.2f}")

            c4, c5, c6 = st.columns(3)
            c4.metric(t("mc_exp_depr"), f"{result.expected_depreciation_pct:+.2f}%")
            c5.metric(t("mc_prob_10"), f"{result.prob_depreciation_gt_10pct * 100:.1f}%")
            c6.metric(t("mc_prob_20"), f"{result.prob_depreciation_gt_20pct * 100:.1f}%")

            # Fan chart
            st.markdown(f"**{t('mc_fan_title')}**")
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=fan_df["day"], y=fan_df["p95"], mode="lines",
                line=dict(width=0), showlegend=False, hoverinfo="skip",
            ))
            fig.add_trace(go.Scatter(
                x=fan_df["day"], y=fan_df["p05"], mode="lines",
                line=dict(width=0), fill="tonexty",
                fillcolor="rgba(31, 119, 180, 0.15)",
                name="p05 – p95",
            ))
            fig.add_trace(go.Scatter(
                x=fan_df["day"], y=fan_df["p50"], mode="lines",
                line=dict(width=3, color="rgb(31, 119, 180)"),
                name="p50 (median)",
            ))
            fig.update_layout(
                height=420,
                xaxis_title="Days from today",
                yaxis_title=f"{ccy_choice} in UZS",
                margin=dict(l=10, r=10, t=20, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)


# =====================================================================
# Tab 3 — Deposit Comparator
# =====================================================================
with tabs[2]:
    st.subheader(t("dep_header"))
    st.write(t("dep_subheader"))

    col1, col2 = st.columns(2)
    with col1:
        principal = st.number_input(
            t("dep_principal"), min_value=100_000.0, value=10_000_000.0, step=500_000.0,
        )
        uzs_rate = st.number_input(
            t("dep_uzs_rate"), min_value=0.0, max_value=60.0, value=20.0, step=0.5,
        )
        horizon = st.selectbox(
            t("dep_horizon"), options=[6, 12, 24, 36], index=1,
        )
    with col2:
        usd_rate = st.number_input(
            t("dep_usd_rate"), min_value=0.0, max_value=20.0, value=4.0, step=0.25,
        )
        expected_dep = st.number_input(
            t("dep_expected_dep"), min_value=-50.0, max_value=100.0, value=10.0, step=0.5,
        )

    dc = DepositComparator()
    r = dc.compare(
        principal_uzs=principal,
        uzs_rate_pct=uzs_rate,
        usd_rate_pct=usd_rate,
        horizon_months=horizon,
        expected_uzs_depreciation_pct=expected_dep,
    )

    c1, c2, c3 = st.columns(3)
    c1.metric(t("dep_breakeven"), f"{r.breakeven_depreciation_pct:.2f}%")
    c2.metric(t("dep_uzs_final"), f"{r.uzs_final_uzs:,.0f} UZS")
    c3.metric(t("dep_usd_final"), f"{r.usd_final_uzs_at_expected:,.0f} UZS")

    if r.winner_at_expected == "UZS":
        st.success(t("dep_verdict_uzs"))
    else:
        st.warning(t("dep_verdict_usd"))

    st.caption(
        f"{t('dep_winner')}: **{r.winner_at_expected}** · "
        f"breakeven = {r.breakeven_depreciation_pct:.2f}%"
    )


# =====================================================================
# Tab 4 — Nasiya Calculator
# =====================================================================
with tabs[3]:
    st.subheader(t("nas_header"))
    st.write(t("nas_subheader"))

    col1, col2 = st.columns(2)
    with col1:
        item_price = st.number_input(
            t("nas_price"), min_value=100_000.0, value=5_000_000.0, step=100_000.0,
        )
        down = st.number_input(
            t("nas_down"), min_value=0.0, value=0.0, step=100_000.0,
        )
    with col2:
        monthly = st.number_input(
            t("nas_monthly"), min_value=10_000.0, value=500_000.0, step=50_000.0,
        )
        n_months = st.number_input(
            t("nas_months"), min_value=1, max_value=48, value=12, step=1,
        )

    if down >= item_price:
        st.error("Down payment must be less than item price.")
    else:
        calc = NasiyaCalculator()
        r = calc.compute(item_price, down, monthly, n_months)

        c1, c2, c3 = st.columns(3)
        c1.metric(t("nas_apr"), f"{r.annual_apr_pct:.2f}%")
        c2.metric(t("nas_total_paid"), f"{r.total_paid:,.0f} UZS")
        c3.metric(t("nas_total_interest"), f"{r.total_interest_paid:,.0f} UZS")

        if r.verdict == "FAIR":
            st.success(t("nas_verdict_fair"))
        elif r.verdict == "EXPENSIVE":
            st.warning(t("nas_verdict_expensive"))
        else:
            st.error(t("nas_verdict_extreme"))

        deposit_rate = st.number_input(
            t("nas_deposit_rate"), min_value=0.0, max_value=60.0, value=20.0, step=0.5,
        )
        cmp_result = calc.compare_to_cash_investment(r, deposit_rate)
        st.markdown(f"**{t('nas_vs_deposit')}**")
        if cmp_result["recommendation"] == "CASH":
            st.info(f"💡 {t('nas_recommend_cash')} "
                    f"(nasiya APR {r.annual_apr_pct:.2f}% > deposit {deposit_rate:.2f}%)")
        else:
            st.info(f"💡 {t('nas_recommend_nasiya')} "
                    f"(nasiya APR {r.annual_apr_pct:.2f}% ≤ deposit {deposit_rate:.2f}%)")


# =====================================================================
# Tab 5 — Business Stress Tester
# =====================================================================
with tabs[4]:
    st.subheader(t("biz_header"))
    st.write(t("biz_subheader"))

    col1, col2 = st.columns(2)
    with col1:
        rent = st.number_input(t("biz_rent"), min_value=0.0, value=5_000_000.0, step=500_000.0)
        utilities = st.number_input(t("biz_utilities"), min_value=0.0, value=1_000_000.0, step=100_000.0)
        staff = st.number_input(t("biz_staff"), min_value=0.0, value=6_000_000.0, step=500_000.0)
        other = st.number_input(t("biz_other"), min_value=0.0, value=1_000_000.0, step=100_000.0)
    with col2:
        sale_price = st.number_input(t("biz_price"), min_value=1_000.0, value=50_000.0, step=1_000.0)
        cogs = st.number_input(t("biz_cogs"), min_value=0.0, value=25_000.0, step=1_000.0)
        import_share = st.slider(t("biz_import_share"), 0, 100, 50)
        units = st.number_input(t("biz_units"), min_value=0.0, value=500.0, step=10.0)

    inputs = BusinessInputs(
        monthly_rent_uzs=rent,
        monthly_utilities_uzs=utilities,
        monthly_staff_uzs=staff,
        monthly_other_fixed_uzs=other,
        avg_sale_price_uzs=sale_price,
        cogs_per_unit_uzs=cogs,
        imported_share_pct=float(import_share),
        monthly_units_sold=units,
    )

    tester = BusinessStressTester()
    scenarios = tester.run_scenarios(inputs)

    st.markdown(f"**{t('biz_results')}**")
    rows = []
    for s in scenarios:
        rows.append({
            t("biz_scenario"): s.name,
            t("biz_profit"): round(s.monthly_profit),
            t("biz_be_units"): round(s.break_even_units, 1),
            t("biz_mos"): round(s.margin_of_safety_pct, 1),
            t("biz_fixed"): round(s.monthly_fixed),
            t("biz_cogs_adjusted"): round(s.adjusted_cogs),
        })
    df_results = pd.DataFrame(rows)
    st.dataframe(df_results, use_container_width=True, hide_index=True)

    # Color-coded bar of monthly profits
    fig = go.Figure(go.Bar(
        x=[s.name for s in scenarios],
        y=[s.monthly_profit for s in scenarios],
        marker_color=["#2ca02c" if s.monthly_profit >= 0 else "#d62728" for s in scenarios],
    ))
    fig.update_layout(
        height=380,
        xaxis_title=t("biz_scenario"),
        yaxis_title=t("biz_profit"),
        margin=dict(l=10, r=10, t=20, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)

# =====================================================================
# Tab 6 — Macro Monitor
# =====================================================================
with tabs[5]:
    st.subheader(t("macro_header"))
    st.write(t("macro_subheader"))

    try:
        macro_df = storage.read_macro()
    except Exception as exc:
        st.error(f"Could not read macro data: {exc}")
        macro_df = pd.DataFrame()

    if macro_df.empty:
        st.info(t("macro_no_data"))
    else:
        # Pivot: rows = period, columns = indicator_key
        pivot = macro_df.pivot_table(
            index="period", columns="indicator_key", values="value", aggfunc="last"
        ).sort_index()

        st.dataframe(pivot, use_container_width=True)

        # Simple line chart of all indicators (scaled by unit)
        fig = go.Figure()
        for col in pivot.columns:
            fig.add_trace(go.Scatter(
                x=pivot.index, y=pivot[col], mode="lines+markers", name=col,
            ))
        fig.update_layout(
            height=400,
            xaxis_title=t("macro_period"),
            yaxis_title=t("macro_value"),
            margin=dict(l=10, r=10, t=20, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)
        
# ---------- Footer ----------
st.markdown("---")
st.caption(t("footer"))