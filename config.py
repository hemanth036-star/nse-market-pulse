"""Project configuration: tickers, sectors, paths, parameters."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "market.duckdb"

# Nifty 50 index symbol on Yahoo Finance
INDEX_TICKER = "^NSEI"

# Nifty 50 constituents -> sector.
# NOTE: index composition changes twice a year. Verify against
# https://www.nseindia.com/ (Nifty 50 constituents) and edit this dict.
# Tickers that fail to download are skipped automatically.
NIFTY50 = {
    "ADANIENT": "Metals & Mining", "ADANIPORTS": "Services",
    "APOLLOHOSP": "Healthcare", "ASIANPAINT": "Consumer Durables",
    "AXISBANK": "Banking", "BAJAJ-AUTO": "Automobile",
    "BAJFINANCE": "Financial Services", "BAJAJFINSV": "Financial Services",
    "BEL": "Capital Goods", "BHARTIARTL": "Telecom",
    "CIPLA": "Healthcare", "COALINDIA": "Oil Gas & Energy",
    "DRREDDY": "Healthcare", "EICHERMOT": "Automobile",
    "ETERNAL": "Consumer Services", "GRASIM": "Construction Materials",
    "HCLTECH": "IT", "HDFCBANK": "Banking",
    "HDFCLIFE": "Financial Services", "HINDALCO": "Metals & Mining",
    "HINDUNILVR": "FMCG", "ICICIBANK": "Banking",
    "INDIGO": "Services", "INFY": "IT",
    "ITC": "FMCG", "JIOFIN": "Financial Services",
    "JSWSTEEL": "Metals & Mining", "KOTAKBANK": "Banking",
    "LT": "Construction", "M&M": "Automobile",
    "MARUTI": "Automobile", "MAXHEALTH": "Healthcare",
    "NESTLEIND": "FMCG", "NTPC": "Power",
    "ONGC": "Oil Gas & Energy", "POWERGRID": "Power",
    "RELIANCE": "Oil Gas & Energy", "SBILIFE": "Financial Services",
    "SBIN": "Banking", "SHRIRAMFIN": "Financial Services",
    "SUNPHARMA": "Healthcare", "TATACONSUM": "FMCG",
    "TMPV": "Automobile", "TATASTEEL": "Metals & Mining",
    "TCS": "IT", "TECHM": "IT",
    "TITAN": "Consumer Durables", "TRENT": "Consumer Services",
    "ULTRACEMCO": "Construction Materials", "WIPRO": "IT",
}

HISTORY_YEARS = 3          # years of daily history to load
ROLL_WINDOW = 20           # trading days for rolling stats (~1 month)
Z_THRESHOLD = 3.0          # |z| above this = anomaly
RISK_FREE_RATE = 0.065     # annual, approx. Indian 10Y G-Sec yield
TRADING_DAYS = 252
