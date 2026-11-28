"""Anomaly detection on daily stock moves.

Two methods, combined:
  1. Statistical: |return z-score| or |volume z-score| > Z_THRESHOLD,
     where z is computed against the trailing ROLL_WINDOW days (no look-ahead).
  2. ML: Isolation Forest per stock on [ret_z, vol_z, range_pct] -
     catches unusual *combinations* (e.g. moderate price move on huge volume).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

sys.path.append(str(Path(__file__).resolve().parents[1]))
from config import Z_THRESHOLD  # noqa: E402

FEATURES = ["ret_z", "vol_z", "range_pct"]
CONTAMINATION = 0.01   # expect ~1% of days to be anomalous


def detect(con) -> pd.DataFrame:
    df = con.execute("SELECT * FROM zscores").df().dropna(subset=FEATURES)

    df["z_flag"] = (df["ret_z"].abs() > Z_THRESHOLD) | (df["vol_z"].abs() > Z_THRESHOLD)

    df["if_score"] = np.nan
    df["if_flag"] = False
    for t, g in df.groupby("ticker"):
        if len(g) < 100:
            continue
        model = IsolationForest(n_estimators=200, contamination=CONTAMINATION,
                                random_state=42)
        X = g[FEATURES].to_numpy()
        df.loc[g.index, "if_flag"] = model.fit_predict(X) == -1
        df.loc[g.index, "if_score"] = -model.score_samples(X)   # higher = more unusual

    df["method"] = np.select(
        [df.z_flag & df.if_flag, df.z_flag, df.if_flag],
        ["Both", "Z-score", "Isolation Forest"], default="")
    df["direction"] = np.where(df["ret"] >= 0, "Up", "Down")
    out = df[df.method != ""].copy()
    out["severity"] = out[["ret_z", "vol_z"]].abs().max(axis=1)

    con.register("anom", out)
    con.execute("""CREATE OR REPLACE TABLE anomalies AS
                   SELECT date, ticker, sector, close, ret, volume, ret_z, vol_z,
                          range_pct, if_score, method, direction, severity
                   FROM anom ORDER BY date DESC, severity DESC""")
    counts = out["method"].value_counts().to_dict()
    print(f"  anomalies: {len(out):,} flagged {counts}")
    return out
