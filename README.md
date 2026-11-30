# 📈 NSE Market Pulse

**Nifty 50 analytics and anomaly-detection dashboard**: an automated pipeline that tracks India's top 50 stocks, measures sector trends and risk, and flags unusual price and volume moves.

🔗 **Live dashboard:** https://nse-market-pulse.streamlit.app/

![dashboard](docs/dashboard.png)

---

## Problem
Nobody can watch 50 stocks by hand every day. Sudden price or volume spikes often signal news, earnings surprises or risk events, and they're easy to miss. This project automates the monitoring and puts it all in one dashboard.

## Architecture
```
Yahoo Finance (yfinance)
        │  daily, Mon–Fri 17:00 IST (GitHub Actions)
        ▼
  ETL (Python) ──► DuckDB  [prices, stocks]
                      │
                      ▼
        SQL analytics layer (window functions, CTEs)
        [daily_metrics, zscores, breadth, sector_daily, risk_summary, latest]
                      │
                      ▼
        Anomaly detection (rolling z-score + Isolation Forest)  [anomalies]
                      │
                      ▼
              Streamlit dashboard (5 tabs)
```

## Features
| Tab | What it shows |
|---|---|
| Market overview | Nifty 50 trend, top gainers/losers, market breadth (advancers − decliners) |
| Sectors | Sector returns for the chosen period, monthly sector-returns heatmap |
| Risk | 1Y return vs volatility, beta, Sharpe ratio, max drawdown per stock |
| Correlation | Clustered correlation matrix, most and least correlated pairs |
| Anomalies | Flagged days by method and severity, price chart with anomaly markers, CSV export |

## Methodology
- **Returns and rolling stats** are computed in SQL with window functions. Rolling mean and std use only the *previous* 20 trading days, so there's no look-ahead bias.
- **Z-score detector**: a day is flagged if |return z| > 3 or |log-volume z| > 3.
- **Isolation Forest** (per stock, features: return z, volume z, intraday range) catches unusual *combinations*, such as a modest price move on a huge volume spike.
- **Risk metrics** (trailing 1Y): annualised volatility, beta vs Nifty 50, Sharpe ratio (risk-free rate 6.5%), max drawdown.

## Key findings
> Fill these in from `analysis/eda.ipynb` after running on real data.
1. Real returns have fat tails: |z| > 3 days happen on **X%** of days, versus 0.27% under a normal distribution.
2. **Sector** led over the last year (**+X%**), and **Sector** lagged (**−X%**).
3. **X%** of volume spikes came with a price move larger than 2%.

## Tech stack
Python · pandas · DuckDB (SQL) · scikit-learn · Plotly · Streamlit · GitHub Actions

## Run locally
```bash
git clone https://github.com/<you>/nse-market-pulse.git
cd nse-market-pulse
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m etl.fetch_data          # real data (needs internet); use --demo for synthetic data
streamlit run app/streamlit_app.py
```

## Project structure
```
├── config.py                 # tickers, sectors, parameters
├── etl/fetch_data.py         # download → DuckDB, then builds analytics + anomalies
├── sql/metrics.sql           # analytics layer (window functions, CTEs)
├── analysis/metrics.py       # runs the SQL layer
├── analysis/eda.ipynb        # exploratory analysis and findings
├── models/anomaly.py         # z-score + Isolation Forest detection
├── app/streamlit_app.py      # dashboard
└── .github/workflows/daily_etl.yml   # scheduled daily refresh
```

## Future work
- Real-time intraday streaming (WebSockets → Kafka) instead of a daily batch
- Telegram/email alerts for new anomalies
- Link anomalies to news headlines and earnings dates

*For educational purposes only. Not investment advice.*
