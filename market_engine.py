import pandas as pd
import yfinance as yf
import io
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

MULTPL_CAPE_URL = "https://www.multpl.com/shiller-pe/table/by-month"
DBMF_FUND_URL = "https://www.imgp.com/us/fund/US53700T8273-imgp-dbi-managed-futures-strategy-etf/"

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
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        resp = requests.get(MULTPL_CAPE_URL, headers=headers, timeout=5)
        resp.raise_for_status()
        tables = pd.read_html(io.StringIO(resp.text))
        df_cape = tables[0].iloc[:, :2].copy()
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


def get_dbmf_holdings(include_collateral: bool = False) -> tuple[pd.DataFrame, str]:
    """
    Fetches DBMF daily holdings from iMGP.
    Returns (cleaned_dataframe, source_note).
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }

    try:
        resp = requests.get(DBMF_FUND_URL, headers=headers, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # 1. Look for a direct CSV/Excel holdings link on the page
        csv_url = None
        for a in soup.find_all("a", href=True):
            href = a["href"]
            text = a.get_text(" ", strip=True).lower()
            if (".csv" in href.lower() or "holding" in href.lower()) and (
                "holding" in text or "csv" in text or "download" in text
            ):
                csv_url = urljoin(DBMF_FUND_URL, href)
                break

        if csv_url:
            csv_resp = requests.get(csv_url, headers=headers, timeout=15)
            csv_resp.raise_for_status()
            # Skip any top metadata header rows if present
            lines = csv_resp.text.splitlines()
            header_idx = next(
                (i for i, line in enumerate(lines[:10]) if "weight" in line.lower() or "cusip" in line.lower() or "ticker" in line.lower()),
                0,
            )
            raw_df = pd.read_csv(io.StringIO("\n".join(lines[header_idx:])))
            source_note = "iMGP Direct Holdings CSV"
        else:
            # 2. Fallback to parsing HTML tables directly from the fund page
            tables = pd.read_html(io.StringIO(resp.text))
            if not tables:
                return pd.DataFrame(), "No holdings table found on iMGP page."
            raw_df = max(tables, key=len)
            source_note = "iMGP Fund Page Table"

        # Normalize column names dynamically
        raw_df = raw_df.dropna(how="all").copy()
        cols_lower = {c: str(c).strip().lower() for c in raw_df.columns}

        name_col = next(
            (orig for orig, low in cols_lower.items() if any(k in low for k in ["name", "description", "holding", "security"])),
            raw_df.columns[0],
        )
        weight_col = next(
            (orig for orig, low in cols_lower.items() if any(k in low for k in ["weight", "%", "net asset", "notional"])),
            raw_df.columns[-1],
        )
        ticker_col = next(
            (orig for orig, low in cols_lower.items() if any(k in low for k in ["ticker", "symbol", "identifier"])),
            None,
        )

        clean_df = pd.DataFrame()
        if ticker_col:
            clean_df["Ticker"] = raw_df[ticker_col].astype(str).str.strip()
        clean_df["Contract / Security"] = raw_df[name_col].astype(str).str.strip()

        # Clean percentage strings like "12.45%" or "-8.30%"
        clean_df["Weight (%)"] = (
            raw_df[weight_col]
            .astype(str)
            .str.replace("%", "", regex=False)
            .str.replace(",", "", regex=False)
            .str.strip()
        )
        clean_df["Weight (%)"] = pd.to_numeric(clean_df["Weight (%)"], errors="coerce")
        clean_df = clean_df.dropna(subset=["Weight (%)"])

        # Filter out T-Bills / Cash collateral unless requested
        if not include_collateral:
            collateral_pattern = r"TREASURY BILL|T-BILL|U\.S\. DOLLAR|CASH|REPO|LIQUIDITY|GOVERNMENT"
            mask = clean_df["Contract / Security"].str.contains(collateral_pattern, case=False, na=False)
            clean_df = clean_df[~mask].copy()

        # Add Direction tag and sort by largest absolute exposure
        clean_df["Direction"] = clean_df["Weight (%)"].apply(
            lambda w: "Long" if w > 0 else ("Short" if w < 0 else "Flat")
        )
        clean_df = clean_df.reindex(
            clean_df["Weight (%)"].abs().sort_values(ascending=False).index
        ).reset_index(drop=True)

        return clean_df, source_note

    except Exception as e:
        return pd.DataFrame(), f"Fetch error: {e}"   

if __name__ == "__main__":
    market_df = fetch_market_data()
    print(f"\nMarket DataFrame shape: {market_df.shape}")
    print("\nLatest non-null values:")
    print(market_df.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None))
    dbmf_df, dbmf_source = get_dbmf_holdings()
    print(f"\nDBMF Source: {dbmf_source}")
    print(dbmf_df.to_string(index=False))

