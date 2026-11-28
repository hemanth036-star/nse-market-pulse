-- ============================================================
-- NSE Market Pulse: analytics layer (DuckDB SQL)
-- Built from the raw `prices` and `stocks` tables.
-- {W} = rolling window, {TD} = trading days/year, {RF} = risk-free rate
-- ============================================================

-- 1. Daily returns + rolling features (window functions)
CREATE OR REPLACE TABLE daily_metrics AS
WITH base AS (
    SELECT p.*,
           close / LAG(close) OVER w - 1                     AS ret,
           LN(NULLIF(volume, 0))                             AS log_vol,
           (high - low) / NULLIF(close, 0)                   AS range_pct
    FROM prices p
    WINDOW w AS (PARTITION BY ticker ORDER BY date)
)
SELECT b.*,
       s.sector,
       -- rolling stats use the PREVIOUS {W} days only (no look-ahead)
       AVG(ret)        OVER prev AS ret_mean_prev,
       STDDEV_SAMP(ret) OVER prev AS ret_std_prev,
       AVG(log_vol)    OVER prev AS lv_mean_prev,
       STDDEV_SAMP(log_vol) OVER prev AS lv_std_prev,
       STDDEV_SAMP(ret) OVER cur * SQRT({TD}) AS vol_annual_{W}d,
       close / MAX(close) OVER (PARTITION BY ticker ORDER BY date
                                ROWS UNBOUNDED PRECEDING) - 1 AS drawdown
FROM base b
LEFT JOIN stocks s USING (ticker)
WINDOW prev AS (PARTITION BY ticker ORDER BY date
                ROWS BETWEEN {W} PRECEDING AND 1 PRECEDING),
       cur  AS (PARTITION BY ticker ORDER BY date
                ROWS BETWEEN {W_1} PRECEDING AND CURRENT ROW);

-- 2. Z-scores of return and volume vs the trailing window
CREATE OR REPLACE TABLE zscores AS
SELECT date, ticker, sector, close, volume, ret, range_pct,
       (ret - ret_mean_prev)  / NULLIF(ret_std_prev, 0) AS ret_z,
       (log_vol - lv_mean_prev) / NULLIF(lv_std_prev, 0) AS vol_z
FROM daily_metrics
WHERE ticker <> 'NIFTY50' AND ret IS NOT NULL;

-- 3. Market breadth: advancers vs decliners per day
CREATE OR REPLACE TABLE breadth AS
SELECT date,
       COUNT(*) FILTER (WHERE ret > 0) AS advancers,
       COUNT(*) FILTER (WHERE ret < 0) AS decliners,
       ROUND(COUNT(*) FILTER (WHERE ret > 0) * 1.0
             / NULLIF(COUNT(*) FILTER (WHERE ret < 0), 0), 2) AS ad_ratio
FROM daily_metrics
WHERE ticker <> 'NIFTY50' AND ret IS NOT NULL
GROUP BY date;

-- 4. Sector daily returns (equal-weighted)
CREATE OR REPLACE TABLE sector_daily AS
SELECT date, sector, AVG(ret) AS sector_ret, COUNT(*) AS n_stocks
FROM daily_metrics
WHERE ticker <> 'NIFTY50' AND ret IS NOT NULL
GROUP BY date, sector;

-- 5. Risk summary per stock over the last 1 year (beta, Sharpe, max drawdown)
CREATE OR REPLACE TABLE risk_summary AS
WITH last_year AS (
    SELECT d.ticker, d.sector, d.date, d.ret, d.close, m.ret AS mkt_ret
    FROM daily_metrics d
    JOIN daily_metrics m ON m.date = d.date AND m.ticker = 'NIFTY50'
    WHERE d.ticker <> 'NIFTY50'
      AND d.date >= (SELECT MAX(date) FROM prices) - INTERVAL 365 DAY
      AND d.ret IS NOT NULL AND m.ret IS NOT NULL
),
with_dd AS (
    SELECT *,
           close / MAX(close) OVER (PARTITION BY ticker ORDER BY date
                                    ROWS UNBOUNDED PRECEDING) - 1 AS dd
    FROM last_year
)
SELECT ticker, ANY_VALUE(sector) AS sector,
       PRODUCT(1 + ret) - 1                                AS return_1y,
       STDDEV_SAMP(ret) * SQRT({TD})                       AS volatility,
       COVAR_SAMP(ret, mkt_ret) / VAR_SAMP(mkt_ret)        AS beta,
       (AVG(ret) * {TD} - {RF}) / (STDDEV_SAMP(ret) * SQRT({TD})) AS sharpe,
       MIN(dd)                                             AS max_drawdown
FROM with_dd
GROUP BY ticker;

-- 6. Latest snapshot per stock (for gainers/losers)
CREATE OR REPLACE TABLE latest AS
SELECT ticker, sector, date, close, ret, volume
FROM daily_metrics
WHERE ticker <> 'NIFTY50'
QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) = 1;
