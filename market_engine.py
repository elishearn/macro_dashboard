import pandas as pd
import yfinance as yf

MULTPL_CAPE_URL = "https://www.multpl.com/shiller-pe/table/by-month"

def fetch_spx_data(start_date="2005-01-01"):
    """Fetches daily S&P 500 (^GSPC) closes and computes the 200-day SMA and % distance."""
    print("Downloading S&P 500 (^GSPC) daily history...")
    fetch_start = (pd.to_datetime(start_date) - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
    
    spx = yf.download("^GSPC", start=fetch_start, progress=False, auto_adjust=True)
    
    if isinstance(spx.columns, pd.MultiIndex):
        close = spx["Close"]["^GSPC"]
    else:
        close = spx["Close"]
        
    df_spx = pd.DataFrame({"SPX_Close": close})
    df_spx.index = pd.to_datetime(df_spx.index).tz_localize(None)
    df_spx = df_spx.sort_index()
    
    df_spx["SPX_200DMA"] = df_spx["SPX_Close"].rolling(window=200).mean()
    df_spx["SPX_vs_200DMA_Pct"] = ((df_spx["SPX_Close"] / df_spx["SPX_200DMA"]) - 1) * 100
    
    return df_spx.loc[df_spx.index >= start_date]

def fetch_shiller_cape(start_date="2005-01-01"):
    """Fetches up-to-date monthly Shiller CAPE history from Multpl."""
    print("Downloading current Shiller CAPE series from Multpl...")
    try:
        tables = pd.read_html(
            MULTPL_CAPE_URL,
            storage_options={"User-Agent": "Mozilla/5.0"}
        )
        df_cape = tables[0].copy()
        df_cape.columns = ["Date", "Shiller_CAPE_Reported"]
        
        df_cape["Date"] = pd.to_datetime(df_cape["Date"])
        # Strip any dagger/estimate symbols if present and convert to float
        df_cape["Shiller_CAPE_Reported"] = (
            df_cape["Shiller_CAPE_Reported"]
            .astype(str)
            .str.replace(r"[^\d.]", "", regex=True)
        )
        df_cape["Shiller_CAPE_Reported"] = pd.to_numeric(df_cape["Shiller_CAPE_Reported"], errors="coerce")
        df_cape = df_cape.dropna().set_index("Date").sort_index()
        
        # Normalize index to Month-Start so it aligns cleanly with macro series
        df_cape.index = df_cape.index.to_period("M").to_timestamp()
        # Deduplicate in case both a month-start and current-day estimate exist in the same month
        df_cape = df_cape[~df_cape.index.duplicated(keep="last")]
        
        return df_cape.loc[df_cape.index >= start_date]
    except Exception as e:
        print(f"Warning: Failed to fetch Shiller CAPE from Multpl: {e}")
        return pd.DataFrame(columns=["Shiller_CAPE_Reported"])

def fetch_market_data(start_date="2005-01-01"):
    """Combines daily SPX/200DMA with live-updated Shiller CAPE."""
    df_spx = fetch_spx_data(start_date=start_date)
    df_cape = fetch_shiller_cape(start_date=start_date)
    
    df_market = df_spx.join(df_cape, how="outer").sort_index()
    
    # Forward-fill monthly Shiller CAPE onto daily trading dates
    df_market["Shiller_CAPE"] = df_market["Shiller_CAPE_Reported"].ffill()
    df_market["CAPE_Earnings_Yield_Pct"] = (1.0 / df_market["Shiller_CAPE"]) * 100
    
    return df_market

if __name__ == "__main__":
    market_df = fetch_market_data()
    print(f"\nMarket DataFrame shape: {market_df.shape}")
    print("\nLatest non-null values:")
    print(market_df.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None))