import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from fred_engine import fetch_macro_mvp_data
from market_engine import fetch_market_data, get_dbmf_holdings

def get_latest(series, default=None):
    clean = series.dropna()
    return clean.iloc[-1] if not clean.empty else default

# 1. Configure wide browser layout
st.set_page_config(page_title="Macro Conditions", layout="wide")
st.title("Macro & Structural Profit Regime Dashboard")

view_mode = st.query_params.get("view", "desktop")
is_mobile = (view_mode == "mobile")

st.caption("v1.2.1 · Mobile view" if is_mobile else "v1.2.1")

def render_chart(fig, is_mobile, desktop_height=460, mobile_height=340):
    if is_mobile:
        fig.update_layout(
            height=mobile_height,
            hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            margin=dict(l=10, r=10, t=40, b=20),
        )
        fig.update_xaxes(fixedrange=True)
        fig.update_yaxes(fixedrange=True)
        config = {"displayModeBar": False}
    else:
        fig.update_layout(height=desktop_height, hovermode="x unified")
        config = {"displayModeBar": True}

    st.plotly_chart(fig, width="stretch", config=config)

# 2. Cache data for 1 hour (3600 seconds)
@st.cache_data(ttl=3600)
def load_cached_data():
    macro_df = fetch_macro_mvp_data(start_date="2005-01-01")
    mkt_df = fetch_market_data(start_date="2005-01-01")
    combined = macro_df.join(mkt_df, how="outer").sort_index().ffill()
    if {"CAPE_Earnings_Yield_Pct", "Real_Yield_10Y"}.issubset(combined.columns):
        combined["Excess_CAPE_Yield_Pct"] = combined["CAPE_Earnings_Yield_Pct"] - combined["Real_Yield_10Y"]
    return combined

df = load_cached_data()
@st.cache_data(ttl=3600, show_spinner=False)
def load_cached_dbmf(include_collateral: bool = False):
    return get_dbmf_holdings(include_collateral=include_collateral)

# Helper function to get the latest non-NaN value, exact date, and post-2005 median
def get_metric_stats(series):
    clean = series.dropna()
    return clean.iloc[-1], clean.index[-1].strftime("%Y-%m-%d"), clean.median()

# Extract latest readings, dates, and historical medians
cp_val, cp_date, cp_med = get_metric_stats(df["Corp_Profit_Share_Pct"])
lb_val, lb_date, lb_med = get_metric_stats(df["Labor_Share_GDI_Pct"])
ry_val, ry_date, _      = get_metric_stats(df["Real_Yield_10Y"])
be_val, be_date, _      = get_metric_stats(df["Breakeven_10Y"])

cx_val, cx_date, _      = get_metric_stats(df["Capex_to_CashFlow_Pct"])
ps_val, ps_date, _      = get_metric_stats(df["Personal_Saving_Rate"])
hy_val, hy_date, _      = get_metric_stats(df["HY_Credit_Spread"])
cc_val, cc_date, _      = get_metric_stats(df["CCC_to_HY_Ratio"])

# 3. Top KPI Cards: Row 1 (Regime, Distribution & Hurdle Rate)
row1 = st.columns(2) + st.columns(2) if is_mobile else st.columns(4)
row1[0].metric(
    label="Corp Profits / GDI",
    value=f"{cp_val:.2f}%",
    delta=f"{cp_val - cp_med:+.2f}% vs 20Y med ({cp_med:.1f}%)",
    delta_color="off",
    help=f"Latest Qtr: {cp_date} | Benchmark: Post-2005 median ({cp_med:.2f}%)"
)
row1[1].metric(
    label="Labor Comp / GDI",
    value=f"{lb_val:.2f}%",
    delta=f"{lb_val - lb_med:+.2f}% vs 20Y med ({lb_med:.1f}%)",
    delta_color="off",
    help=f"Latest Qtr: {lb_date} | Benchmark: Post-2005 median ({lb_med:.2f}%)"
)
row1[2].metric(
    label="Real 10Y Yield",
    value=f"{ry_val:.2f}%",
    delta=f"{ry_val - 2.00:+.2f}% vs 2.0% hurdle",
    delta_color="inverse",
    help=f"As of {ry_date} | Benchmark: 2.00% real cost-of-capital hurdle (red above)"
)
row1[3].metric(
    label="10Y Breakeven",
    value=f"{be_val:.2f}%",
    delta=f"{be_val - 2.00:+.2f}% vs 2.0% target",
    delta_color="off" if 1.80 <= be_val <= 2.30 else "inverse",
    help=f"As of {be_date} | Benchmark: 2.00% Fed target (neutral gray within 1.8%–2.3%)"
)

# Top KPI Cards: Row 2 (Gravity & Exhaustion Tripwires)
row2 = st.columns(2) + st.columns(2) if is_mobile else st.columns(4)
row2[0].metric(
    label="Capex / Net Cash Flow",
    value=f"{cx_val:.1f}%",
    delta=f"{cx_val - 115.0:+.1f}% vs 115% norm (110–120%)",
    delta_color="inverse",
    help=f"Latest Qtr: {cx_date} | Normal expansion band: 110%–120% (below 100% = cash surplus; above 120% = rising external credit dependence)"
)
row2[1].metric(
    label="Personal Saving Rate",
    value=f"{ps_val:.1f}%",
    delta=f"{ps_val - 6.0:+.1f}% vs 6.0% floor",
    delta_color="normal",
    help=f"Latest Mo: {ps_date} | Benchmark: 6.0% pre-2020 consumer buffer floor (red below)"
)
row2[2].metric(
    label="HY Credit Spread",
    value=f"{hy_val:.2f}%",
    delta=f"{hy_val - 4.00:+.2f}% vs 4.0% stress line",
    delta_color="inverse",
    help=f"As of {hy_date} | Benchmark: 4.00% high-yield stress threshold (red above)"
)
row2[3].metric(
    label="CCC / HY Distress Ratio",
    value=f"{cc_val:.2f}x",
    delta=f"{cc_val - 3.50:+.2f}x vs 3.50x bifurcation",
    delta_color="inverse",
    help=f"As of {cc_date} | Benchmark: 3.50x lower-tier distress bifurcation (red above)"
)

st.divider()

# 4. Interactive Timeframe Filter
timeframe = st.radio(
    "Select Chart Timeframe:",
    ["1Y", "5Y", "10Y", "All (Since 2005)"],
    index=2,
    horizontal=True
)

latest_date = df.index.max()

if timeframe == "1Y":
    plot_df = df.loc[latest_date - pd.DateOffset(years=1):]
elif timeframe == "5Y":
    plot_df = df.loc[latest_date - pd.DateOffset(years=5):]
elif timeframe == "10Y":
    plot_df = df.loc[latest_date - pd.DateOffset(years=10):]
else:
    plot_df = df

# 5. Four-Pillar Tabs
tab1, tab2, tab3, tab4 = st.tabs([
    "1. Regime-Adjusted Valuation",
    "2. Cash Flow Conversion & Credit",
    "3. Kalecki-Levy Demand Floor",
    "4. Physical Bottleneck & Inflation"
])

# --- PILLAR 1: REGIME-ADJUSTED VALUATION ---
with tab1:
    st.info(
        "**Thesis Context:** Elevated CAPE multiples can persist under asset-light, high-margin monopoly regimes, "
        "but valuation gravity takes hold if **real hurdle rates** compress the Excess CAPE Yield or if **S&P 500 price trend** breaks its 200-day moving average."
    )

    st.subheader("S&P 500 Price Trend vs. 200-Day Moving Average")
    fig_spx = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.7, 0.3]
    )
    spx_clean = plot_df.dropna(subset=["SPX_Close"])
    fig_spx.add_trace(
        go.Scatter(x=spx_clean.index, y=spx_clean["SPX_Close"], name="S&P 500", line=dict(color="#1f77b4")),
        row=1, col=1
    )
    fig_spx.add_trace(
        go.Scatter(x=spx_clean.index, y=spx_clean["SPX_200DMA"], name="200-Day SMA", line=dict(color="#ff7f0e", dash="dash")),
        row=1, col=1
    )
    fig_spx.add_trace(
        go.Scatter(
            x=spx_clean.index, y=spx_clean["SPX_vs_200DMA_Pct"],
            name="% vs 200-DMA", line=dict(color="#2ca02c"), fill="tozeroy"
        ),
        row=2, col=1
    )
    fig_spx.add_hline(y=0, line_dash="dash", line_color="#d62728", annotation_text="0% Trend Line", row=2, col=1)

    fig_spx.update_yaxes(title_text="Index Level", row=1, col=1)
    fig_spx.update_yaxes(title_text="% Diff", row=2, col=1)
    render_chart(fig_spx, is_mobile, desktop_height=460, mobile_height=360)

    st.subheader("Shiller CAPE vs. Excess CAPE Yield (CAPE Earnings Yield minus 10Y Real Yield)")
    # Pull latest non-null values for the live decomposition subtitle
    latest_cape_yield = get_latest(df.get("CAPE_Earnings_Yield_Pct", pd.Series(dtype=float)))
    latest_real_10y = get_latest(df.get("Real_Yield_10Y", pd.Series(dtype=float)))

    if latest_cape_yield is not None and latest_real_10y is not None:
        latest_ecy = latest_cape_yield - latest_real_10y
        st.markdown(
            f"**Current Decomposition:** CAPE Earnings Yield **{latest_cape_yield:.2f}%** "
            f"- 10Y Real Yield **{latest_real_10y:.2f}%** "
            f"= Excess CAPE Yield **{latest_ecy:+.2f}%**"
        )
    else:
        st.caption("Shiller CAPE & Excess CAPE Yield data currently unavailable.")
    cape_med = df["Shiller_CAPE"].dropna().median()
    fig_cape = make_subplots(specs=[[{"secondary_y": True}]])
    cape_clean = plot_df.dropna(subset=["Shiller_CAPE"])

    fig_cape.add_trace(
        go.Scatter(
            x=cape_clean.index,
            y=cape_clean["Shiller_CAPE"],
            name="Shiller CAPE (x)",
            line=dict(color="#9467bd", width=2),
            hovertemplate="<b>Shiller CAPE:</b> %{y:.1f}x<extra></extra>",
        ),
        secondary_y=False,
    )

    fig_cape.add_trace(
        go.Scatter(
            x=cape_clean.index,
            y=cape_clean["Excess_CAPE_Yield_Pct"],
            name="Excess CAPE Yield (%)",
            line=dict(color="#17becf", dash="dot", width=2),
            customdata=cape_clean[["CAPE_Earnings_Yield_Pct", "Real_Yield_10Y"]],
            hovertemplate=(
                "<b>Excess CAPE Yield:</b> %{y:.2f}%<br>"
                "CAPE Earnings Yield: %{customdata[0]:.2f}%<br>"
                "10Y Real Yield: %{customdata[1]:.2f}%<extra></extra>"
            ),
        ),
        secondary_y=True,
    )

    # Release 0-anchor on left axis & standardize ticks on right axis
    fig_cape.update_yaxes(
        title_text="Shiller CAPE (x)",
        secondary_y=False,
        rangemode="normal",
        autorange=True,
    )
    fig_cape.update_yaxes(
        title_text="Excess CAPE Yield (%)",
        secondary_y=True,
        rangemode="normal",
        autorange=True,
        showgrid=False,
        dtick=1.0,
    )

    fig_cape.add_hline(
        y=cape_med,
        line_dash="dash",
        line_color="gray",
        annotation_text=f"Post-2005 CAPE Med ({cape_med:.1f}x)",
        annotation_position="top left",
        secondary_y=False,
    )
    fig_cape.add_hline(
        y=1.5,
        line_dash="dot",
        line_color="#d62728",
        annotation_text="1.5% Thin Equity Risk Cushion",
        annotation_position="top right",
        annotation_font_color="#d62728",
        secondary_y=True,
    )
    fig_cape.update_layout(height=380, hovermode="x unified")
    fig_cape.update_yaxes(title_text="Shiller CAPE (x)", secondary_y=False)
    fig_cape.update_yaxes(title_text="Excess CAPE Yield (%)", secondary_y=True)
    render_chart(fig_cape, is_mobile)

    st.divider()
    col_head, col_opt = st.columns([3, 1])
    with col_head:
        st.subheader("DBMF Trend-Following Positioning (Futures Sleeve)")
    with col_opt:
        show_collateral = st.checkbox("Show T-Bill collateral", value=False)

    dbmf_df, dbmf_source = load_cached_dbmf(include_collateral=show_collateral)

    if not dbmf_df.empty:
        st.dataframe(
            dbmf_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Weight (%)": st.column_config.NumberColumn(
                    "NAV Weight (%)",
                    format="%+.2f%%",
                    help="Accounting market value / unrealized P&L weight as % of fund NAV (sign indicates Long/Short direction).",
                ),
            },
        )
        st.caption(f"Source: {dbmf_source} • Sorted by absolute weight")
    else:
        st.warning(f"DBMF holdings unavailable ({dbmf_source}).")

# --- PILLAR 2: CASH FLOW CONVERSION & CREDIT ---
with tab2:
    st.info(
        "**Thesis Context:** Asset-light compounders lose their structural edge when capex intensity outruns internal cash flow "
        "(crossing above **100%**) and forces reliance on external capital markets—especially if **CCC distress** begins bifurcating from broad credit."
    )

    st.subheader("Capex Intensity: Nonresidential Fixed Investment / Corporate Net Cash Flow (%)")
    fig_cx = go.Figure()
    fig_cx.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Capex_to_CashFlow_Pct"],
        name="Capex / Net Cash Flow (%)", line=dict(color="#1f77b4", width=2.5), connectgaps=True
    ))
    # Shaded normal operating band (110% - 120%)
    fig_cx.add_hrect(
        y0=110,
        y1=120,
        fillcolor="rgba(128, 128, 128, 0.14)",
        line_width=0,
        annotation_text="Normal Expansion Band (110%–120%)",
        annotation_position="top left",
        annotation_font_color="gray",
    )

    # Neutral 100% reference line (cash-flow self-funded threshold)
    fig_cx.add_hline(
        y=100,
        line_dash="dot",
        line_color="gray",
        annotation_text="100% Self-Funded Line (Cash Surplus Below)",
        annotation_position="bottom right",
        annotation_font_color="gray",
    )
    
    fig_cx.update_layout(
            height=380,
            hovermode="x unified",
            yaxis_title="Percent of Net Cash Flow (%)",
            yaxis=dict(range=[85, 135]),
        )
    st.plotly_chart(fig_cx, width="stretch")
    with st.expander("Analytical Breadcrumbs: Interpreting Capex Intensity & Credit Tripwires", expanded=False):
        st.markdown(
            """
            * **Baseline Context (~110%–120%):** Under normal post-2010 conditions, aggregate Private Nonresidential Fixed Investment (`PNFI`) runs ~10%–18% above Corporate Net Cash Flow (`CNCF`), meaning businesses routinely tap modest external funding for growth CapEx.
            * **Q4 2017 Spike (~180%):** One-time accounting artifact from the Tax Cuts and Jobs Act (TCJA) deemed repatriation tax temporarily depressing `CNCF`—not a credit blowout.
            * **Cash-Funded vs. Debt-Fueled Regime:** Unlike late-cycle credit bubbles (1999–2000 or 2006–2007, when `PNFI / CNCF` surged above 125%–140%), the current AI/infrastructure CapEx boom has remained tethered to internal cash generation (even dipping below 100% into net cash surplus in early 2026).
            * **The Minsky Tripwire to Watch:** Because `PNFI` and `CNCF` are economy-wide aggregates, mega-cap hyperscaler free cash flow can mask rising leverage among second-tier borrowers. Watch for `PNFI / CNCF` breaking decisively above **120%** *at the same time* that `HY_IG_Spread_Diff` or `CCC_to_HY_Ratio` widens—that signals the shift from self-funded CapEx to balance-sheet fragility.
            """
        )

    st.subheader("Credit Market Stress: HY & IG Spreads vs. CCC-to-HY Distress Ratio (Rolling 3Y FRED Window)")
    credit_clean = plot_df.dropna(subset=["HY_Credit_Spread", "CCC_to_HY_Ratio"])
    fig_cred = make_subplots(specs=[[{"secondary_y": True}]])
    fig_cred.add_trace(
        go.Scatter(x=credit_clean.index, y=credit_clean["HY_Credit_Spread"], name="HY OAS (%)", line=dict(color="#1f77b4")),
        secondary_y=False
    )
    fig_cred.add_trace(
        go.Scatter(x=credit_clean.index, y=credit_clean["IG_Credit_Spread"], name="IG OAS (%)", line=dict(color="#2ca02c")),
        secondary_y=False
    )
    fig_cred.add_trace(
        go.Scatter(
            x=credit_clean.index, y=credit_clean["CCC_to_HY_Ratio"],
            name="CCC / HY Ratio (x)", line=dict(color="#d62728", dash="dot")
        ),
        secondary_y=True
    )
    fig_cred.update_yaxes(title_text="OAS Spread (%)", secondary_y=False, dtick=1.0)
    fig_cred.update_yaxes(title_text="CCC / HY Multiple (x)", secondary_y=True, showgrid=False, dtick=0.25)

    fig_cred.add_hline(
        y=4.0,
        line_dash="dash",
        line_color="#1f77b4",
        annotation_text="4.0% HY Stress Line",
        annotation_position="top left",
        annotation_font_color="#1f77b4",
        secondary_y=False,
    )
    fig_cred.add_hline(
        y=3.5,
        line_dash="dash",
        line_color="#d62728",
        annotation_text="3.50x CCC Bifurcation",
        annotation_position="bottom left",
        annotation_font_color="#d62728",
        secondary_y=True,
    )
    fig_cred.update_layout(height=380, hovermode="x unified")
    render_chart(fig_cred, is_mobile)
    c1, c2, c3 = st.columns(3)

    with c1:
        with st.container(border=True):
            st.markdown("#### 1. Broad Credit Plumbing")
            st.markdown(
                "**Watch:** `HY OAS` (< 4.0%) & `IG OAS`\n\n"
                "Measures whether healthy and mid-tier corporations can still roll debt smoothly. "
                "When `HY OAS` stays **below 4.0%**, equity pullbacks are usually valuation or positioning resets rather than credit freezes."
            )

    with c2:
        with st.container(border=True):
            st.markdown("#### 2. Tail Bifurcation (`CCC / HY`)")
            st.markdown(
                "**Watch:** `CCC / HY Ratio` (> 3.50x)\n\n"
                "Tracks whether the weakest, most leveraged borrowers (`CCC`) are being priced out relative to standard High Yield. "
                "A rising ratio above **3.50x** signals **bottom-up credit tightening** even while headline HY looks calm."
            )

    with c3:
        with st.container(border=True):
            st.markdown("#### 3. Correction Playbook")
            st.markdown(
                "* **HY < 4.0% + CCC/HY > 3.5x:** Early-stage selectivity; avoid weak balance sheets, but no systemic freeze.\n"
                "* **HY > 4.0% + Widening IG:** Systemic risk-off; validates defensive tilt (`TIPS` / `DBMF` / cash)."
            )
    
    # --- Live SLOOS C&I Lending Standards Readout ---
    if "SLOOS_CI_Tightening" in plot_df.columns and not plot_df["SLOOS_CI_Tightening"].dropna().empty:
        latest_sloos = plot_df["SLOOS_CI_Tightening"].dropna().iloc[-1]

        if latest_sloos > 20.0:
            sloos_badge = f"🔴 **Bank Credit Rationing (`SLOOS C&I`: {latest_sloos:+.1f}%):**"
            sloos_msg = (
                "Net tightening exceeds the **+20%** credit-crunch threshold—banks are actively restricting commercial loan supply, "
                "which historically leads CapEx cuts and broader HY spread widening by 1–2 quarters."
            )
        elif latest_sloos > 0.0:
            sloos_badge = f"🟡 **Selective Bank Underwriting (`SLOOS C&I`: {latest_sloos:+.1f}%):**"
            sloos_msg = (
                "Banks remain net-tightening on C&I loans—confirming the bottom-up credit selectivity seen in `CCC / HY` "
                "without yet signaling an acute bank credit freeze."
            )
        else:
            sloos_badge = f"🟢 **Easing Bank Lending Standards (`SLOOS C&I`: {latest_sloos:+.1f}%):**"
            sloos_msg = (
                "Banks are net-easing C&I loan standards—keeping commercial credit channels open despite elevated Treasury yields."
            )

        with st.container(border=True):
            st.markdown(f"🏦 {sloos_badge} {sloos_msg}")

# --- PILLAR 3: KALECKI-LEVY DEMAND FLOOR ---
with tab3:
    st.info(
        "**Thesis Context:** Under the Kalecki-Levy profit identity, record corporate profit shares rely on persistent **government deficits** "
        "and **household dissaving**. Watch for fiscal consolidation, labor reclaiming GDI share, or an exhausted consumer buffer (**Saving Rate < 6.0%**)."
    )

    st.subheader("GDI Split: Corporate Profits vs. Employee Compensation (% of GDI)")
    fig_gdi = make_subplots(specs=[[{"secondary_y": True}]])

    fig_gdi.add_trace(
        go.Scatter(
            x=plot_df.index,
            y=plot_df["Corp_Profit_Share_Pct"],
            name="Corp Profits / GDI (%)",
            line=dict(color="#2ca02c", width=2.2),
            connectgaps=True,
        ),
        secondary_y=False,
    )
    fig_gdi.add_trace(
        go.Scatter(
            x=plot_df.index,
            y=plot_df["Labor_Share_GDI_Pct"],
            name="Employee Comp / GDI (%)",
            line=dict(color="#1f77b4", dash="dot", width=2),
            connectgaps=True,
        ),
        secondary_y=True,
    )

    # Explicit median lines + annotations pinned to their true y-axes (avoids add_hline secondary_y bug)
    fig_gdi.add_shape(
        type="line",
        xref="paper", x0=0, x1=1,
        yref="y", y0=cp_med, y1=cp_med,
        line=dict(color="#2ca02c", dash="dash", width=1.2),
    )
    fig_gdi.add_annotation(
        xref="paper", x=0.01, xanchor="left",
        yref="y", y=cp_med, yanchor="bottom",
        text=f"20Y Profit Med ({cp_med:.1f}%)",
        showarrow=False,
        font=dict(color="#2ca02c", size=11),
    )

    fig_gdi.add_shape(
        type="line",
        xref="paper", x0=0, x1=1,
        yref="y2", y0=lb_med, y1=lb_med,
        line=dict(color="#1f77b4", dash="dash", width=1.2),
    )
    fig_gdi.add_annotation(
        xref="paper", x=0.01, xanchor="left",
        yref="y2", y=lb_med, yanchor="top",
        text=f"20Y Labor Med ({lb_med:.1f}%)",
        showarrow=False,
        font=dict(color="#1f77b4", size=11),
    )

    # Dynamic tight bounds per axis so the ~9% -> ~13% profit shift uses the full canvas
    cp_s = pd.concat([plot_df["Corp_Profit_Share_Pct"].dropna(), pd.Series([cp_med])])
    lb_s = pd.concat([plot_df["Labor_Share_GDI_Pct"].dropna(), pd.Series([lb_med])])

    cp_pad = max((cp_s.max() - cp_s.min()) * 0.20, 0.8)
    lb_pad = max((lb_s.max() - lb_s.min()) * 0.15, 0.8)

    fig_gdi.update_layout(
        height=380,
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=45, b=30),
    )
    fig_gdi.update_yaxes(
        title_text="Corp Profit Share (%)",
        range=[cp_s.min() - cp_pad, cp_s.max() + cp_pad],
        title_font=dict(color="#2ca02c"),
        tickfont=dict(color="#2ca02c"),
        secondary_y=False,
    )
    fig_gdi.update_yaxes(
        title_text="Labor Share (%)",
        range=[lb_s.min() - lb_pad, lb_s.max() + lb_pad],
        title_font=dict(color="#1f77b4"),
        tickfont=dict(color="#1f77b4"),
        showgrid=False,
        secondary_y=True,
    )
    st.plotly_chart(fig_gdi, width="stretch")

    # Dynamic analytical breadcrumbs grounded in Kalecki-Levy mechanics
    latest_cp = plot_df["Corp_Profit_Share_Pct"].dropna().iloc[-1]
    latest_lb = plot_df["Labor_Share_GDI_Pct"].dropna().iloc[-1]
    cp_spread = latest_cp - cp_med
    lb_spread = latest_lb - lb_med

    if latest_cp > cp_med + 1.5 and latest_lb < lb_med - 1.5:
        regime_tag = "🟢 **Elevated Profit Shelf (Capital-Favored Regime):**"
        thesis_note = (
            f"Corporate profit share ({latest_cp:.1f}%, **{cp_spread:+.1f} pp** vs. 20Y med) has broken out above its pre-2020 ceiling "
            f"while labor share ({latest_lb:.1f}%, **{lb_spread:+.1f} pp**) sits near multi-decade lows. "
            "Per Kalecki-Levy accounting, persistent post-COVID fiscal deficits and low household saving rates keep this shelf elevated—"
            "helping justify structurally higher equity multiples than 2005–2019 baselines."
        )
    elif latest_cp < cp_med - 0.5:
        regime_tag = "🔴 **Margin Compression Regime:**"
        thesis_note = (
            f"Corporate profit share ({latest_cp:.1f}%, **{cp_spread:+.1f} pp** vs. 20Y med) has rolled below its structural median, "
            "signaling either fiscal impulse contraction, rising net interest drag, or wage/input cost squeeze."
        )
    else:
        regime_tag = "🟡 **Historical Equilibrium Band:**"
        thesis_note = (
            f"Corporate profit share ({latest_cp:.1f}%, **{cp_spread:+.1f} pp** vs. 20Y med) and labor share ({latest_lb:.1f}%) "
            "are tracking near their 20-year norms, offering no structural multiple-expansion tailwind."
        )

    st.caption(
        f"{regime_tag} {thesis_note}\n\n"
        "🧭 **What breaks the ceiling?** Because `CP / GDI` is a slow-moving quarterly ratio, watch your faster tripwires for exhaustion: "
        "**(1)** Federal deficit contraction (`FYFSGDA188S`) paired with rising household saving (`PSAVERT`), "
        "**(2)** a widening **Corporate Financing Gap** (`(PNFI - CNCF) / GDP`) if AI/CapEx outpaces cash flow, or "
        "**(3)** credit spread widening (`BAMLH0A0HYM2`) / consumer debt stress (`CDSP`)."
    )

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Consumer Buffer vs. Debt Service")
        fig_cons = go.Figure()
        fig_cons.add_trace(go.Scatter(
            x=plot_df.index, y=plot_df["Personal_Saving_Rate"],
            name="Personal Saving Rate (%)", line=dict(color="#1f77b4"), connectgaps=True
        ))
        fig_cons.add_trace(go.Scatter(
            x=plot_df.index, y=plot_df["Consumer_Debt_Service"],
            name="Debt Service (% Disp. Income)", line=dict(color="#ff7f0e"), connectgaps=True
        ))
        fig_cons.add_hline(
            y=6.0, line_dash="dash", line_color="#d62728",
            annotation_text="6.0% Historical Buffer Floor"
        )
        fig_cons.update_layout(height=360, hovermode="x unified", yaxis_title="Percent (%)")
        st.plotly_chart(fig_cons, width="stretch")

    with col_right:
        st.subheader("Federal Surplus / Deficit (% of GDP)")
        fig_fiscal = go.Figure()
        fiscal_clean = plot_df.dropna(subset=["Fed_Surplus_Deficit_GDP"])
        fig_fiscal.add_trace(go.Bar(
            x=fiscal_clean.index, y=fiscal_clean["Fed_Surplus_Deficit_GDP"],
            name="Federal Surplus/Deficit (% GDP)", marker_color="#d62728"
        ))
        fig_fiscal.add_hline(
            y=-3.5, line_dash="dash", line_color="gray",
            annotation_text="-3.5% Pre-2020 Deficit Norm"
        )
        fig_fiscal.update_layout(height=360, hovermode="x unified", yaxis_title="Percent of GDP (%)")
        st.plotly_chart(fig_fiscal, width="stretch")
    # --- Analytical Breadcrumbs: Consumer Buffer vs. Fiscal Prop ---
    latest_psav = plot_df["Personal_Saving_Rate"].dropna().iloc[-1]
    latest_cdsp = plot_df["Consumer_Debt_Service"].dropna().iloc[-1]
    latest_def = plot_df["Fed_Surplus_Deficit_GDP"].dropna().iloc[-1]  # Negative = deficit (% of GDP)
    cushion_ratio = latest_psav / latest_cdsp if latest_cdsp > 0 else 0.0

    if latest_psav < 4.5:
        sav_tag = "🔴 **Depleted Saving Buffer (Liquidity Trap Zone):**"
        sav_note = (
            f"Personal saving sits at **{latest_psav:.1f}%** (well below your **6.0%** historical buffer floor), "
            f"putting the Consumer Cushion Ratio (`PSAVERT / CDSP`) at **{cushion_ratio:.2f}x** against **{latest_cdsp:.1f}%** debt service. "
            "With mortgage rate lock-in freezing housing turnover and making home equity extraction prohibitively expensive, "
            "households lack their traditional housing liquidity buffer—leaving aggregate demand directly exposed to any labor market softening."
        )
    elif latest_psav < 6.0:
        sav_tag = "🟡 **Sub-Floor Saving Buffer:**"
        sav_note = (
            f"Personal saving at **{latest_psav:.1f}%** sits below the **6.0%** historical floor "
            f"(Consumer Cushion Ratio: **{cushion_ratio:.2f}x** vs. **{latest_cdsp:.1f}%** debt service), leaving thin margin for error while housing equity remains locked up."
        )
    else:
        sav_tag = "🟢 **Healthy Household Buffer:**"
        sav_note = (
            f"Personal saving at **{latest_psav:.1f}%** clears the **6.0%** historical buffer floor "
            f"(Consumer Cushion Ratio: **{cushion_ratio:.2f}x**), providing a solid shock absorber despite housing lock-in."
        )

    if latest_def <= -5.0:
        def_note = (
            f"Meanwhile, the federal deficit at **{abs(latest_def):.1f}% of GDP** (well wider than the **3.5%** pre-2020 norm) "
            "continues to act as a massive Kalecki-Levy income floor—replacing missing household saving with public-sector net injections."
        )
    else:
        def_note = (
            f"With the federal deficit narrower at **{abs(latest_def):.1f}% of GDP** (closer to the **3.5%** pre-2020 norm), "
            "fiscal policy is providing less of an offset to thin household saving buffers."
        )

    st.caption(
        f"{sav_tag} {sav_note}\n\n"
        f"🏛️ **The Kalecki-Levy Offset:** {def_note} "
        "**What breaks the floor:** If the federal deficit narrows toward the **-3.5%** norm *while* `Personal_Saving_Rate` remains trapped below 6.0% "
        "and housing equity stays locked, households hit a hard liquidity wall—watch credit card delinquencies (`DRCCLACBS`) and real PCE (`PCEC96`) for the snap."
    )

# --- PILLAR 4: PHYSICAL BOTTLENECK & INFLATION ---
with tab4:
    st.info(
        "**Thesis Context:** Physical supply constraints, commodity spikes, or sticky inflation expectations force real yields higher "
        "and prevent the Fed from cutting rates to rescue multiples if growth slows."
    )

    st.subheader("10-Year Inflation Breakeven, Real Yield & Term Premium")
    fig_rates = go.Figure()
    fig_rates.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Breakeven_10Y"],
        name="10Y Breakeven (%)", line=dict(color="#1f77b4"), connectgaps=True
    ))
    fig_rates.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Real_Yield_10Y"],
        name="10Y Real Yield (%)", line=dict(color="#d62728"), connectgaps=True
    ))
    fig_rates.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Term_Premium_10Y"],
        name="10Y Term Premium (%)", line=dict(color="#7f7f7f", dash="dot"), connectgaps=True
    ))
    fig_rates.add_hline(
        y=2.0, line_dash="dash", line_color="#2ca02c",
        annotation_text="2.0% Fed Target / Real Hurdle",
        annotation_position="bottom left"
    )
    fig_rates.add_hline(y=0.0, line_dash="dot", line_color="gray")
    fig_rates.update_layout(
        height=380,
        hovermode="x unified",
        yaxis_title="Percent (%)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=45, b=30),
    )
    render_chart(fig_rates, is_mobile)

    # --- Analytical Breadcrumbs: Real Hurdle & Physical Bottleneck Regime ---
    latest_be = plot_df["Breakeven_10Y"].dropna().iloc[-1]
    latest_ry = plot_df["Real_Yield_10Y"].dropna().iloc[-1]
    latest_tp = plot_df["Term_Premium_10Y"].dropna().iloc[-1]

    if latest_ry >= 2.0 and latest_be < 2.5:
        rates_tag = "🟠 **Restrictive Real Hurdle / Anchored Inflation Expectations:**"
        rates_note = (
            f"10Y Real Yield (**{latest_ry:.2f}%**) sits well above the **2.0%** hurdle while 10Y Breakeven (**{latest_be:.2f}%**) "
            f"remains contained and Term Premium (**{latest_tp:.2f}%**) grinds higher. "
            "Bond markets are pricing tight real capital costs and fiscal duration supply—not runaway headline inflation."
        )
    elif latest_be >= 2.5:
        rates_tag = "🔴 **Inflation Re-Acceleration Regime:**"
        rates_note = (
            f"10Y Breakeven (**{latest_be:.2f}%**) has broken above **2.5%** alongside a **{latest_ry:.2f}%** real yield, "
            "signaling that upstream cost pressures are passing through into broad inflation expectations—favoring `TIPS` and `GUNR` over long-duration equities."
        )
    else:
        rates_tag = "🟢 **Accommodative Real Rate Regime:**"
        rates_note = (
            f"10Y Real Yield (**{latest_ry:.2f}%**) below the **2.0%** hurdle with anchored breakevens (**{latest_be:.2f}%**) "
            "supports duration and growth-equity multiples."
        )

    st.caption(
        f"{rates_tag} {rates_note}\n\n"
        "⛏️ **Why `PPIACO` vs. Copper Diverges (Picks & Shovels Check):** A rising `PPIACO` index while Industrial Capacity Utilization stays below **80%** "
        "and copper lags reflects **localized grid, electrical equipment, and intermediate bottlenecks**—not broad industrial overheating. "
        "Wait for **Capacity Utilization > 80%**, **10Y Breakeven > 2.5%**, and upstream resource relative strength (`GUNR` / copper) "
        "before concluding raw commodity producers are capturing the rents."
    )

    st.subheader("Industrial Capacity Utilization (%) vs. PPI All Commodities Index")
    fig_phys = make_subplots(specs=[[{"secondary_y": True}]])
    fig_phys.add_trace(
        go.Scatter(
            x=plot_df.index, y=plot_df["Capacity_Utilization"],
            name="Capacity Utilization (%)", line=dict(color="#ff7f0e"), connectgaps=True
        ),
        secondary_y=False
    )
    fig_phys.add_trace(
        go.Scatter(
            x=plot_df.index, y=plot_df["PPI_Commodities"],
            name="PPI Commodities (Index)", line=dict(color="#9467bd", dash="dot"), connectgaps=True
        ),
        secondary_y=True
    )
    fig_phys.add_hline(
        y=80.0, line_dash="dash", line_color="#d62728",
        annotation_text="80.0% Bottleneck Threshold", secondary_y=False
    )
    fig_phys.update_layout(height=380, hovermode="x unified")
    fig_phys.update_yaxes(title_text="Capacity Utilization (%)", secondary_y=False)
    fig_phys.update_yaxes(title_text="PPI Index", secondary_y=True)
    st.plotly_chart(fig_phys, width="stretch")