import io
import os
import re
import requests
import pandas as pd

SHILLER_HOME_URL = "https://shillerdata.com/"
YALE_MIRROR_URL = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"
FALLBACK_CSV_PATH = os.path.join("data", "shiller_cape.csv")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


def _find_ie_data_url() -> str:
    """Scrapes shillerdata.com homepage to locate the current ie_data.xls link (including ?ver= query strings)."""
    resp = requests.get(SHILLER_HOME_URL, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    match = re.search(r'href=["\']([^"\']*ie_data\.xls[^"\']*)["\']', resp.text, re.IGNORECASE)
    if not match:
        raise ValueError("Could not find ie_data.xls link on shillerdata.com")

    href = match.group(1)
    if href.startswith("http"):
        return href
    if href.startswith("//"):
        return "https:" + href
    return SHILLER_HOME_URL.rstrip("/") + "/" + href.lstrip("/")


def _download_shiller_bytes() -> tuple[bytes, str]:
    """Tries shillerdata.com dynamic link first, then direct Yale mirror."""
    try:
        xls_url = _find_ie_data_url()
        resp = requests.get(xls_url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        return resp.content, "Live (shillerdata.com)"
    except Exception as primary_err:
        print(f"[cape_loader] Primary shillerdata.com fetch failed ({primary_err}); trying Yale mirror...")
        resp = requests.get(YALE_MIRROR_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        return resp.content, "Live (Yale Econ Mirror)"


def _parse_shiller_xls(xls_bytes: bytes) -> pd.DataFrame:
    """Parses the 'Data' tab of Shiller's ie_data.xls into a clean monthly DataFrame."""
    raw = pd.read_excel(
        io.BytesIO(xls_bytes),
        sheet_name="Data",
        skiprows=7,
        engine="calamine",
    )

    date_col = raw.columns[0]
    df = raw[[date_col, "P", "CAPE"]].copy()
    df[date_col] = pd.to_numeric(df[date_col], errors="coerce")
    df["P"] = pd.to_numeric(df["P"], errors="coerce")
    df["CAPE"] = pd.to_numeric(df["CAPE"], errors="coerce")
    df = df.dropna(subset=[date_col, "P", "CAPE"])

    date_strs = df[date_col].map(lambda x: f"{x:.2f}")
    years = date_strs.str.slice(0, 4)
    months = date_strs.str.slice(5, 7)
    df["Date"] = pd.to_datetime(years + "-" + months + "-01", errors="coerce")

    df = df.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
    return df[["Date", "P", "CAPE"]]


def _save_local_snapshot(df: pd.DataFrame) -> None:
    """Caches the parsed monthly Shiller table locally for offline resilience."""
    os.makedirs(os.path.dirname(FALLBACK_CSV_PATH), exist_ok=True)
    df.to_csv(FALLBACK_CSV_PATH, index=False)


def _load_local_snapshot() -> pd.DataFrame:
    """Loads cached Shiller data if live download fails."""
    if not os.path.exists(FALLBACK_CSV_PATH):
        raise FileNotFoundError(f"No local fallback found at {FALLBACK_CSV_PATH}")
    df = pd.read_csv(FALLBACK_CSV_PATH, parse_dates=["Date"])
    return df.sort_values("Date").reset_index(drop=True)


def get_shiller_cape_series(live_spx_price: float | None = None) -> tuple[pd.DataFrame, str]:
    """
    Fetches historical monthly CAPE and optionally scales the latest reading
    using live S&P 500 price: Live_CAPE = Latest_CAPE * (live_spx_price / Latest_Shiller_P).
    """
    try:
        xls_bytes, source_status = _download_shiller_bytes()
        df = _parse_shiller_xls(xls_bytes)
        _save_local_snapshot(df)
    except Exception as e:
        print(f"[cape_loader] All live sources failed ({e}); falling back to local CSV...")
        df = _load_local_snapshot()
        source_status = "Cached CSV Fallback"

    if live_spx_price is not None and not df.empty:
        latest_idx = df.index[-1]
        shiller_p = df.loc[latest_idx, "P"]
        shiller_cape = df.loc[latest_idx, "CAPE"]

        if pd.notna(shiller_p) and shiller_p > 0 and pd.notna(shiller_cape):
            scaled_cape = shiller_cape * (live_spx_price / shiller_p)
            live_row = pd.DataFrame([{
                "Date": pd.Timestamp.today().normalize(),
                "P": float(live_spx_price),
                "CAPE": round(float(scaled_cape), 2),
            }])
            if live_row["Date"].iloc[0] > df.loc[latest_idx, "Date"]:
                df = pd.concat([df, live_row], ignore_index=True)
            else:
                df.loc[latest_idx, "CAPE"] = round(float(scaled_cape), 2)
                df.loc[latest_idx, "P"] = float(live_spx_price)

    return df, source_status


if __name__ == "__main__":
    test_spx = 6050.0
    cape_df, status = get_shiller_cape_series(live_spx_price=test_spx)
    print(f"Source: {status}")
    print(f"Total monthly rows loaded: {len(cape_df)}")
    print("\nLast 5 rows (including live-scaled reading):")
    print(cape_df.tail(5).to_string(index=False))