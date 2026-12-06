import os
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from fredapi import Fred

load_dotenv()
api_key = os.getenv("FRED_API_KEY") or st.secrets.get("FRED_API_KEY")
fred = Fred(api_key=api_key)

FRED_SERIES = {
    # Existing MVP Series
    "Breakeven_10Y": "T10YIE",                # Daily (%)
    "Term_Premium_10Y": "THREEFYTP10",        # Daily (%)
    "Corp_Profits": "CP",                     # Quarterly ($ Billions)
    "GDI": "GDI",                             # Quarterly ($ Billions)
    
    # Macro Tripwire Series (Existing)
    "Employee_Comp": "GDICOMP",               # Quarterly ($ Billions)
    "Real_Weekly_Earnings": "LES1252881600Q", # Quarterly (1982-84 CPI Adjusted $)
    "Personal_Saving_Rate": "PSAVERT",        # Monthly (%)
    "Consumer_Debt_Service": "CDSP",          # Quarterly (% of Disposable Income)
    "Nonres_Fixed_Inv": "PNFI",               # Quarterly ($ Billions)
    "Corp_Net_Cash_Flow": "CNCF",             # Quarterly ($ Billions)
    "Fed_Surplus_Deficit_GDP": "FYFSGDA188S", # Annual (% of GDP)

    # Phase 1 Completion: Credit, Curve & High-Frequency Labor
    "HY_Credit_Spread": "BAMLH0A0HYM2",       # Daily (%)
    "CCC_Credit_Spread": "BAMLH0A3HYC",       # Daily (%)
    "IG_Credit_Spread": "BAMLC0A0CM",         # Daily (%)
    "Financial_Conditions": "NFCI",           # Weekly (Index)
    "Treasury_10Y": "DGS10",                  # Daily (%)
    "Yield_Curve_10Y2Y": "T10Y2Y",            # Daily (%)
    "Initial_Claims": "ICSA",                 # Weekly (Persons)
    "Unemployment_Rate": "UNRATE",            # Monthly (%)
    "Real_PCE": "PCEC96",                     # Monthly (Chained 2017 $)
    "SLOOS_CI_Tightening": "DRTSCILM",  # Quarterly: Net % of domestic banks tightening C&I loan standards

    # Physical Bottleneck & Fiscal Frequency Polish
    "PPI_Commodities": "PPIACO",              # Monthly (Index)
    "Capacity_Utilization": "TCU",            # Monthly (%)
    "Fed_Expenditures": "FGEXPND"             # Quarterly ($ Billions)
}

def fetch_macro_mvp_data(start_date="2005-01-01"):
    """Fetches all configured FRED series and computes structural & pillar ratios."""
    print("Connecting to FRED and downloading series...")
    
    series_dict = {}
    for col_name, ticker in FRED_SERIES.items():
        try:
            series_dict[col_name] = fred.get_series(ticker, observation_start=start_date)
        except Exception as e:
            print(f"Warning: Failed to fetch {col_name} ({ticker}): {e}")
    
    df = pd.DataFrame(series_dict)
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()

    # 1. Forward-fill mixed frequencies (Quarterly/Monthly/Weekly -> Daily)
    #    and bridge any T+1 reporting lag on BAML* credit spreads
    df = df.ffill()

    # 2. Compute derived credit-stress ratios (post-ffill)
    if {"HY_Credit_Spread", "IG_Credit_Spread", "CCC_Credit_Spread"}.issubset(df.columns):
        df["HY_IG_Spread_Diff"] = df["HY_Credit_Spread"] - df["IG_Credit_Spread"]
        df["CCC_to_HY_Ratio"] = df["CCC_Credit_Spread"] / df["HY_Credit_Spread"]
    
    # --- Pillar 1 & 2: Cash Flow Conversion & Corporate Margins (Quarterly) ---
    df["Corp_Profit_Share_Pct"] = (df["Corp_Profits"] / df["GDI"]) * 100
    df["Labor_Share_GDI_Pct"] = (df["Employee_Comp"] / df["GDI"]) * 100
    df["Capex_to_CashFlow_Pct"] = (df["Nonres_Fixed_Inv"] / df["Corp_Net_Cash_Flow"]) * 100
    df["Corp_Financing_Gap_Pct"] = ((df["Nonres_Fixed_Inv"] - df["Corp_Net_Cash_Flow"]) / df["GDI"]) * 100

    # --- Pillar 3: Kalecki-Levy Demand Floor ---
    # PSAVERT is Monthly while CDSP is Quarterly; forward-fill CDSP only for this ratio calculation
    cdsp_aligned = df["Consumer_Debt_Service"].ffill()
    df["Consumer_Cushion_Ratio"] = df["Personal_Saving_Rate"] / cdsp_aligned
    df.loc[df["Personal_Saving_Rate"].isna(), "Consumer_Cushion_Ratio"] = pd.NA

    # --- Pillar 4 & Valuation: Real Rates & Physical Bottlenecks ---
    # DGS10 and T10YIE are both Daily
    df["Real_Yield_10Y"] = df["Treasury_10Y"] - df["Breakeven_10Y"]
    
    # YoY % Change on Monthly PPI Commodities (12-month lag on non-null monthly observations)
    ppi_monthly = df["PPI_Commodities"].resample("ME").last().dropna()
    df["PPI_Commodities_YoY"] = (ppi_monthly.pct_change(12) * 100.0).reindex(df.index, method="ffill")

    # Sahm Rule Indicator (3-mo avg UNRATE minus 12-mo low of 3-mo avg)
    unrate_monthly = df["Unemployment_Rate"].resample("ME").last().dropna()
    unrate_3m = unrate_monthly.rolling(3).mean()
    sahm_monthly = unrate_3m - unrate_3m.rolling(12).min()
    df["Sahm_Rule_Indicator"] = sahm_monthly.reindex(df.index, method="ffill")
    
    return df

if __name__ == "__main__":
    data = fetch_macro_mvp_data()
    print(f"DataFrame shape: {data.shape}")
    print("\nLatest non-null value for each column:")
    latest_vals = data.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None)
    print(latest_vals)