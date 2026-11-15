import os
import pandas as pd
from dotenv import load_dotenv
from fredapi import Fred

load_dotenv()
api_key = os.getenv("FRED_API_KEY")
fred = Fred(api_key=api_key)

FRED_SERIES = {
    # Existing MVP Series
    "Breakeven_10Y": "T10YIE",                # Daily
    "Term_Premium_10Y": "THREEFYTP10",        # Daily
    "Corp_Profits": "CP",                     # Quarterly
    "GDI": "GDI",                             # Quarterly
    
    # Macro Tripwire Series
    "Employee_Comp": "GDICOMP",               # Quarterly
    "Real_Weekly_Earnings": "LES1252881600Q", # Quarterly (1982-84 CPI Adjusted $)
    "Personal_Saving_Rate": "PSAVERT",        # Monthly (%)
    "Consumer_Debt_Service": "CDSP",          # Quarterly (% of Disposable Income)
    "Nonres_Fixed_Inv": "PNFI",               # Quarterly ($ Billions)
    "Corp_Net_Cash_Flow": "CNCF",             # Quarterly ($ Billions)
    "Fed_Surplus_Deficit_GDP": "FYFSGDA188S"  # Annual (% of GDP)
}

def fetch_macro_mvp_data(start_date="2005-01-01"):
    """Fetches all configured FRED series and computes structural ratios."""
    print("Connecting to FRED and downloading series...")
    
    series_dict = {}
    for col_name, ticker in FRED_SERIES.items():
        series_dict[col_name] = fred.get_series(ticker, observation_start=start_date)
    
    df = pd.DataFrame(series_dict)
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    
    # Structural Ratios (computed only on quarters where both series report)
    df["Corp_Profit_Share_Pct"] = (df["Corp_Profits"] / df["GDI"]) * 100
    df["Labor_Share_GDI_Pct"] = (df["Employee_Comp"] / df["GDI"]) * 100
    df["Capex_to_CashFlow_Pct"] = (df["Nonres_Fixed_Inv"] / df["Corp_Net_Cash_Flow"]) * 100
    
    return df

if __name__ == "__main__":
    data = fetch_macro_mvp_data()
    print(f"DataFrame shape: {data.shape}")
    print(data.tail(5))