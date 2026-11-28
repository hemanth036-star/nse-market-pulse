"""Runs the SQL analytics layer (sql/metrics.sql) against DuckDB."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from config import RISK_FREE_RATE, ROLL_WINDOW, ROOT, TRADING_DAYS  # noqa: E402


def build_all(con):
    sql = (ROOT / "sql" / "metrics.sql").read_text()
    sql = (sql.replace("{W_1}", str(ROLL_WINDOW - 1))
              .replace("{W}", str(ROLL_WINDOW))
              .replace("{TD}", str(TRADING_DAYS))
              .replace("{RF}", str(RISK_FREE_RATE)))
    con.execute(sql)
    for t in ["daily_metrics", "zscores", "breadth", "sector_daily", "risk_summary", "latest"]:
        n = con.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0]
        print(f"  built {t:<14} {n:>8,} rows")