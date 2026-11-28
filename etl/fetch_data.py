"""ETL: download Nifty 50 daily OHLCV from Yahoo Finance and load into DuckDB.

Usage:
    python -m etl.fetch_data            # full/incremental load from Yahoo Finance
    python -m etl.fetch_data --demo     # synthetic data (no internet needed)
"""
import argparse
import sys
import time
from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd

sys.path.append(str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from config import DB_PATH, HISTORY_YEARS, INDEX_TICKER, NIFTY50  # noqa: E402

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    date    DATE,
    ticker  VARCHAR,
    open    DOUBLE,
    high    DOUBLE,
    low     DOUBLE,
    close   DOUBLE,
    volume  BIGINT,
    PRIMARY KEY (date, ticker)
);
CREATE TABLE IF NOT EXISTS stocks (
    ticker  VARCHAR PRIMARY KEY,
    sector  VARCHAR
);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute(SCHEMA)
    return con


def start_date(con) -> date:
    """Incremental load: resume from the last loaded date, else full history."""
    last = con.execute("SELECT max(date) FROM prices").fetchall()[0][0]
    if last:
        return last - timedelta(days=5)   # small overlap to catch revisions
    return date.today() - timedelta(days=365 * HISTORY_YEARS)


def _download_one(yf, sym: str, start: date, retries: int = 3) -> pd.DataFrame:
    """Download one symbol with retries (handles flaky network / DNS timeouts)."""
    for attempt in range(1, retries + 1):
        try:
            df = yf.Ticker(sym).history(start=start, auto_adjust=True)
            if not df.empty:
                return df
        except Exception as e:  # network errors, rate limits
            print(f"    {sym}: attempt {attempt} failed ({str(e)[:60]})")
        time.sleep(2 * attempt)
    return pd.DataFrame()


def fetch_yahoo(start: date) -> pd.DataFrame:
    import yfinance as yf

    symbols = {f"{t}.NS": t for t in NIFTY50} | {INDEX_TICKER: "NIFTY50"}
    frames, failed = [], []
    for i, (sym, name) in enumerate(symbols.items(), 1):
        print(f"  [{i:>2}/{len(symbols)}] {sym}", end="\r")
        df = _download_one(yf, sym, start)
        if df.empty:
            failed.append(sym)
            continue
        df = df.reset_index()
        df.columns = [c.lower() for c in df.columns]
        df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
        df["ticker"] = name
        frames.append(df[["date", "ticker", "open", "high", "low", "close", "volume"]])
        time.sleep(0.3)   # be polite to the API
    print()
    if failed:
        print(f"  skipped {len(failed)} tickers (check symbol in config.py): {failed}")
    if not frames:
        sys.exit("No data downloaded - check your internet connection and try again.")
    return pd.concat(frames, ignore_index=True)


def fetch_demo() -> pd.DataFrame:
    """Synthetic but realistic data: correlated GBM with sector factors + shocks."""
    rng = np.random.default_rng(42)
    days = pd.bdate_range(end=date.today(), periods=HISTORY_YEARS * 252)
    n = len(days)
    market = rng.normal(0.0004, 0.009, n)
    sectors = {s: rng.normal(0, 0.006, n) for s in set(NIFTY50.values())}
    frames = []
    for t, sec in NIFTY50.items():
        beta = rng.uniform(0.6, 1.4)
        ret = beta * market + sectors[sec] + rng.normal(0, 0.011, n)
        shock_idx = rng.choice(n, 4, replace=False)            # earnings-like jumps
        ret[shock_idx] += rng.choice([-1, 1], 4) * rng.uniform(0.05, 0.10, 4)
        close = rng.uniform(200, 4000) * np.exp(np.cumsum(ret))
        vol = rng.lognormal(14, 0.3, n)
        vol[shock_idx] *= rng.uniform(3, 6, 4)
        frames.append(pd.DataFrame({
            "date": days, "ticker": t,
            "open": close * (1 + rng.normal(0, 0.004, n)),
            "high": close * (1 + abs(rng.normal(0, 0.008, n))),
            "low": close * (1 - abs(rng.normal(0, 0.008, n))),
            "close": close, "volume": vol.astype("int64"),
        }))
    idx = 22000 * np.exp(np.cumsum(market))
    frames.append(pd.DataFrame({"date": days, "ticker": "NIFTY50", "open": idx,
                                "high": idx * 1.005, "low": idx * 0.995,
                                "close": idx, "volume": 0}))
    return pd.concat(frames, ignore_index=True)


def load(con, df: pd.DataFrame):
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["volume"] = df["volume"].fillna(0).astype("int64")
    con.register("staging", df)
    con.execute("""
        INSERT OR REPLACE INTO prices
        SELECT date, ticker, open, high, low, close, volume FROM staging
    """)
    sectors = pd.DataFrame({"ticker": list(NIFTY50), "sector": list(NIFTY50.values())})
    con.register("sec", sectors)
    con.execute("INSERT OR REPLACE INTO stocks SELECT * FROM sec")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="use synthetic data")
    args = ap.parse_args()

    con = connect()
    if args.demo:
        con.execute("DELETE FROM prices")
        df = fetch_demo()
    else:
        s = start_date(con)
        print(f"Fetching from {s} ...")
        df = fetch_yahoo(s)
    load(con, df)
    n, t, d0, d1 = con.execute(
        "SELECT count(*), count(DISTINCT ticker), min(date), max(date) FROM prices").fetchall()[0]
    print(f"Loaded. prices: {n:,} rows | {t} tickers | {d0} -> {d1}")

    # Build analytics + anomaly tables right after loading
    from analysis.metrics import build_all
    from models.anomaly import detect
    build_all(con)
    detect(con)
    con.close()


if __name__ == "__main__":
    main()