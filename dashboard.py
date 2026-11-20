import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from fred_engine import fetch_macro_mvp_data

# 1. Configure wide browser layout
st.set_page_config(page_title="FRED Macro MVP", layout="wide")
st.title("Macro & Structural Profit Regime Dashboard")

# 2. Cache data for 1 hour (3600 seconds)
@st.cache_data(ttl=3600)
def load_cached_data():
    return fetch_macro_mvp_data(start_date="2005-01-01")

df = load_cached_data()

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
row1 = st.columns(4)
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
row2 = st.columns(4)
row2[0].metric(
    label="Capex / Net Cash Flow",
    value=f"{cx_val:.1f}%",
    delta=f"{cx_val - 100.0:+.1f}% vs 100% self-funded",
    delta_color="inverse",
    help=f"Latest Qtr: {cx_date} | Benchmark: 100.0% internal cash-flow ceiling (red above)"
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

# 5. Tabbed Views for Macro Pillars
tab1, tab2, tab3 = st.tabs([
    "1. Rates & Profit Paradigm",
    "2. Consumer Buying Power Tripwires",
    "3. AI Capex & Fiscal Backstop"
])

with tab1:
    st.subheader("10-Year Inflation Breakeven vs. Term Premium")
    fig_rates = go.Figure()
    fig_rates.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Breakeven_10Y"],
        name="10Y Breakeven (%)", connectgaps=True
    ))
    fig_rates.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Term_Premium_10Y"],
        name="10Y Term Premium (%)", connectgaps=True
    ))
    fig_rates.add_hline(y=0, line_dash="dash", line_color="gray")
    fig_rates.update_layout(height=380, hovermode="x unified", yaxis_title="Percent (%)")
    st.plotly_chart(fig_rates, use_container_width=True)

    st.subheader("GDI Split: Corporate Profits vs. Employee Compensation (% of GDI)")
    fig_gdi = make_subplots(specs=[[{"secondary_y": True}]])
    fig_gdi.add_trace(
        go.Scatter(
            x=plot_df.index, y=plot_df["Corp_Profit_Share_Pct"],
            name="Corp Profits / GDI (%)", line=dict(color="#2ca02c"), connectgaps=True
        ),
        secondary_y=False
    )
    fig_gdi.add_trace(
        go.Scatter(
            x=plot_df.index, y=plot_df["Labor_Share_GDI_Pct"],
            name="Employee Comp / GDI (%)", line=dict(color="#1f77b4", dash="dot"), connectgaps=True
        ),
        secondary_y=True
    )
    fig_gdi.update_layout(height=380, hovermode="x unified")
    fig_gdi.update_yaxes(title_text="Corp Profit Share (%)", secondary_y=False)
    fig_gdi.update_yaxes(title_text="Labor Share (%)", secondary_y=True)
    st.plotly_chart(fig_gdi, use_container_width=True)

with tab2:
    st.subheader("Household Buffer & Debt Strain (Saving Rate vs. Debt Service)")
    fig_cons = go.Figure()
    fig_cons.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Personal_Saving_Rate"],
        name="Personal Saving Rate (%)", connectgaps=True
    ))
    fig_cons.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Consumer_Debt_Service"],
        name="Debt Service / Disposable Income (%)", connectgaps=True
    ))
    fig_cons.update_layout(height=380, hovermode="x unified", yaxis_title="Percent (%)")
    st.plotly_chart(fig_cons, use_container_width=True)

    st.subheader("Median Usual Weekly Real Earnings (1982-84 CPI Adjusted $)")
    fig_wages = go.Figure()
    fig_wages.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Real_Weekly_Earnings"],
        name="Real Weekly Earnings ($)", line=dict(color="#9467bd"), connectgaps=True
    ))
    fig_wages.update_layout(height=350, hovermode="x unified", yaxis_title="Constant Dollars ($)")
    st.plotly_chart(fig_wages, use_container_width=True)

with tab3:
    st.subheader("Nonresidential Fixed Investment (Capex) vs. Corporate Net Cash Flow")
    fig_capex = go.Figure()
    fig_capex.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Nonres_Fixed_Inv"],
        name="Nonres Fixed Investment ($B)", connectgaps=True
    ))
    fig_capex.add_trace(go.Scatter(
        x=plot_df.index, y=plot_df["Corp_Net_Cash_Flow"],
        name="Corporate Net Cash Flow ($B)", connectgaps=True
    ))
    fig_capex.update_layout(height=380, hovermode="x unified", yaxis_title="Billions of Dollars ($)")
    st.plotly_chart(fig_capex, use_container_width=True)

    st.subheader("Federal Surplus / Deficit (% of GDP)")
    fig_fiscal = go.Figure()
    fig_fiscal.add_trace(go.Bar(
        x=plot_df.dropna(subset=["Fed_Surplus_Deficit_GDP"]).index,
        y=plot_df["Fed_Surplus_Deficit_GDP"].dropna(),
        name="Federal Surplus/Deficit (% GDP)",
        marker_color="#d62728"
    ))
    fig_fiscal.add_hline(y=0, line_color="gray")
    fig_fiscal.update_layout(height=350, hovermode="x unified", yaxis_title="Percent of GDP (%)")
    st.plotly_chart(fig_fiscal, use_container_width=True)