"""NSE Market Pulse - Streamlit dashboard.

Run:  streamlit run app/streamlit_app.py
"""
import sys
from datetime import timedelta
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parents[1]))
from config import DB_PATH, Z_THRESHOLD  # noqa: E402

# ---------- palette (validated reference palette) ----------
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#9c9c9c"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
DIVERGING = [[0, "#ec4647"], [0.5, "#efefef"], [1, "#257de0"]]   # red <- 0 -> blue
POS, NEG = "#257de0", "#ec4647"

st.set_page_config(page_title="NSE Market Pulse", page_icon="📈", layout="wide")


def style(fig, height=380):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=40, b=10),
        plot_bgcolor="white", paper_bgcolor="white",
        font=dict(color=TEXT, size=13), title_font=dict(size=15),
        hoverlabel=dict(bgcolor="white", font_color=TEXT),
        legend=dict(orientation="h", y=1.08, x=0),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont_color=TEXT2)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#cccccc", tickfont_color=TEXT2)
    return fig


@st.cache_data(ttl=3600)
def q(sql: str) -> pd.DataFrame:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        return con.execute(sql).df()


if not DB_PATH.exists():
    st.error("No database found. Run `python -m etl.fetch_data` (or `--demo`) first.")
    st.stop()

# ---------- header + global filter ----------
max_d = q("SELECT max(date) d FROM prices")["d"][0].date()
min_d = q("SELECT min(date) d FROM prices")["d"][0].date()

st.title("📈 NSE Market Pulse")
st.caption(f"Nifty 50 analytics & anomaly monitor · data through **{max_d}**")

c1, c2 = st.columns([1, 3])
period = c1.selectbox("Period", ["1M", "3M", "6M", "1Y", "3Y"], index=3)
days = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095}[period]
start = max(min_d, max_d - timedelta(days=days))
sectors_all = q("SELECT DISTINCT sector FROM stocks ORDER BY 1")["sector"].tolist()
sel_sectors = c2.multiselect("Sectors", sectors_all, default=sectors_all)
if not sel_sectors:
    st.info("Select at least one sector.")
    st.stop()
sec_sql = "(" + ",".join(f"'{s}'" for s in sel_sectors) + ")"

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Market overview", "Sectors", "Risk", "Correlation", "🚨 Anomalies"])

# ======================= 1. OVERVIEW =======================
with tab1:
    idx = q(f"SELECT date, close FROM prices WHERE ticker='NIFTY50' "
            f"AND date >= '{start}' ORDER BY date")
    br = q(f"SELECT * FROM breadth WHERE date >= '{start}' ORDER BY date")
    lt = q(f"SELECT * FROM latest WHERE sector IN {sec_sql}")
    n_anom = q(f"SELECT count(*) n FROM anomalies WHERE date >= '{max_d - timedelta(days=7)}'")["n"][0]

    chg = idx["close"].iloc[-1] / idx["close"].iloc[0] - 1
    last_day = idx["close"].iloc[-1] / idx["close"].iloc[-2] - 1
    k = st.columns(4)
    k[0].metric("Nifty 50", f"{idx['close'].iloc[-1]:,.0f}", f"{last_day:+.2%} today")
    k[1].metric(f"Return ({period})", f"{chg:+.2%}")
    k[2].metric("Advancers / Decliners (last day)",
                f"{int(br['advancers'].iloc[-1])} / {int(br['decliners'].iloc[-1])}")
    k[3].metric("Anomalies (last 7 days)", int(n_anom))

    fig = go.Figure(go.Scatter(x=idx.date, y=idx.close, mode="lines",
                               line=dict(color=BLUE, width=2), name="Nifty 50",
                               hovertemplate="%{x|%d %b %Y}<br>%{y:,.0f}<extra></extra>"))
    fig.update_layout(title="Nifty 50 index", hovermode="x unified")
    st.plotly_chart(style(fig), width="stretch")

    a, b = st.columns(2)
    top = pd.concat([lt.nlargest(5, "ret"), lt.nsmallest(5, "ret")]).sort_values("ret")
    fig = go.Figure(go.Bar(
        x=top.ret, y=top.ticker, orientation="h",
        marker_color=[POS if r >= 0 else NEG for r in top.ret],
        text=[f"{r:+.1%}" for r in top.ret], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x:+.2%}<extra></extra>"))
    fig.update_layout(title=f"Top gainers & losers · {lt.date.max():%d %b %Y}")
    fig.update_xaxes(tickformat=".0%")
    a.plotly_chart(style(fig), width="stretch")

    br["net"] = br.advancers - br.decliners
    fig = go.Figure(go.Bar(x=br.date, y=br.net,
                           marker_color=[POS if v >= 0 else NEG for v in br.net],
                           hovertemplate="%{x|%d %b}<br>Net advancers: %{y}<extra></extra>"))
    fig.update_layout(title="Market breadth · advancers minus decliners")
    b.plotly_chart(style(fig), width="stretch")

# ======================= 2. SECTORS =======================
with tab2:
    sd = q(f"SELECT * FROM sector_daily WHERE date >= '{start}' AND sector IN {sec_sql}")
    perf = (sd.groupby("sector")["sector_ret"].apply(lambda r: (1 + r).prod() - 1)
              .sort_values().reset_index(name="ret"))
    fig = go.Figure(go.Bar(x=perf.ret, y=perf.sector, orientation="h",
                           marker_color=[POS if r >= 0 else NEG for r in perf.ret],
                           text=[f"{r:+.1%}" for r in perf.ret], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:+.2%}<extra></extra>"))
    fig.update_layout(title=f"Sector return ({period}, equal-weighted)")
    fig.update_xaxes(tickformat=".0%")
    st.plotly_chart(style(fig, 450), width="stretch")

    sd["month"] = pd.to_datetime(sd.date).dt.to_period("M").astype(str)
    hm = (sd.groupby(["sector", "month"])["sector_ret"]
            .apply(lambda r: (1 + r).prod() - 1).unstack())
    lim = float(hm.abs().max().max())
    fig = px.imshow(hm, color_continuous_scale=DIVERGING, zmin=-lim, zmax=lim,
                    aspect="auto", labels=dict(color="Return"))
    fig.update_traces(hovertemplate="%{y} · %{x}<br>%{z:+.2%}<extra></extra>")
    fig.update_layout(title="Monthly sector returns heatmap",
                      coloraxis_colorbar=dict(tickformat=".0%"))
    st.plotly_chart(style(fig, 480), width="stretch")

# ======================= 3. RISK =======================
with tab3:
    rs = q(f"SELECT * FROM risk_summary WHERE sector IN {sec_sql}")
    st.caption("Trailing 1-year metrics. Sharpe uses a 6.5% risk-free rate.")
    fig = px.scatter(rs, x="volatility", y="return_1y", text="ticker",
                     hover_data={"sector": True, "beta": ":.2f", "sharpe": ":.2f",
                                 "volatility": ":.1%", "return_1y": ":.1%"},
                     color_discrete_sequence=[BLUE])
    fig.update_traces(marker=dict(size=10, line=dict(width=2, color="white")),
                      textposition="top center", textfont=dict(size=10, color=TEXT2))
    fig.add_hline(y=0, line_color="#cccccc")
    fig.update_layout(title="Risk vs return (1Y)",
                      xaxis_title="Annualised volatility", yaxis_title="1Y return")
    fig.update_xaxes(tickformat=".0%"); fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(style(fig, 520), width="stretch")

    st.dataframe(
        rs.sort_values("sharpe", ascending=False), hide_index=True, width="stretch",
        column_config={
            "return_1y": st.column_config.NumberColumn("1Y return", format="percent"),
            "volatility": st.column_config.NumberColumn("Volatility", format="percent"),
            "beta": st.column_config.NumberColumn("Beta", format="%.2f"),
            "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f"),
            "max_drawdown": st.column_config.NumberColumn("Max drawdown", format="percent"),
        })

# ======================= 4. CORRELATION =======================
with tab4:
    r = q(f"SELECT date, ticker, ret FROM daily_metrics WHERE date >= '{start}' "
          f"AND ticker <> 'NIFTY50' AND sector IN {sec_sql}")
    piv = r.pivot(index="date", columns="ticker", values="ret")
    if piv.shape[1] < 2:
        st.info("Select at least two stocks/sectors.")
    else:
        corr = piv.corr()
        # order by hierarchical clustering so related stocks sit together
        from scipy.cluster.hierarchy import leaves_list, linkage
        from scipy.spatial.distance import squareform
        dist = squareform((1 - corr.fillna(0)).clip(lower=0).to_numpy(), checks=False)
        order = corr.columns[leaves_list(linkage(dist, "average"))]
        corr = corr.loc[order, order]
        fig = px.imshow(corr, color_continuous_scale=DIVERGING, zmin=-1, zmax=1,
                        aspect="auto")
        fig.update_traces(hovertemplate="%{x} × %{y}<br>ρ = %{z:.2f}<extra></extra>")
        fig.update_layout(title=f"Return correlation (clustered, {period})")
        st.plotly_chart(style(fig, 700), width="stretch")

        pairs = (corr.where(~pd.DataFrame(
                    [[i >= j for j in range(len(corr))] for i in range(len(corr))],
                    index=corr.index, columns=corr.columns))
                 .stack().sort_values(ascending=False))
        pairs.index.names = ["Stock A", "Stock B"]
        a, b = st.columns(2)
        a.markdown("**Most correlated pairs**")
        a.dataframe(pairs.head(10).rename("ρ").reset_index(), hide_index=True)
        b.markdown("**Least correlated pairs** (diversifiers)")
        b.dataframe(pairs.tail(10).rename("ρ").reset_index(), hide_index=True)

# ======================= 5. ANOMALIES =======================
with tab5:
    st.caption(f"Flagged when |return z| or |volume z| > {Z_THRESHOLD} vs the trailing "
               "20 trading days, or when Isolation Forest marks the day as an outlier.")
    an = q(f"SELECT * FROM anomalies WHERE date >= '{start}' AND sector IN {sec_sql}")
    f1, f2 = st.columns(2)
    methods = f1.multiselect("Method", ["Both", "Z-score", "Isolation Forest"],
                             default=["Both", "Z-score", "Isolation Forest"])
    min_sev = f2.slider("Minimum severity (|z|)", 0.0, 8.0, 3.0, 0.5)
    an = an[an.method.isin(methods) & (an.severity >= min_sev)]

    k = st.columns(3)
    k[0].metric("Anomalies", len(an))
    k[1].metric("Stocks affected", an.ticker.nunique())
    k[2].metric("Down-move share", f"{(an.direction == 'Down').mean():.0%}" if len(an) else "–")

    per = an.groupby("ticker").size().sort_values(ascending=False).head(15).reset_index(name="n")
    fig = go.Figure(go.Bar(x=per.ticker, y=per.n, marker_color=BLUE,
                           hovertemplate="%{x}: %{y} anomalies<extra></extra>"))
    fig.update_layout(title="Most anomalous stocks")
    st.plotly_chart(style(fig, 320), width="stretch")

    tickers = sorted(an.ticker.unique()) or sorted(q("SELECT ticker FROM latest")["ticker"])
    pick = st.selectbox("Inspect a stock", tickers)
    px_ = q(f"SELECT date, close FROM prices WHERE ticker='{pick}' AND date >= '{start}' ORDER BY date")
    pa = an[an.ticker == pick]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=px_.date, y=px_.close, mode="lines", name="Close",
                             line=dict(color=GRAY, width=2),
                             hovertemplate="%{x|%d %b %Y}<br>₹%{y:,.1f}<extra></extra>"))
    for d, col, sym in [("Up", POS, "triangle-up"), ("Down", NEG, "triangle-down")]:
        s = pa[pa.direction == d]
        fig.add_trace(go.Scatter(
            x=s.date, y=s.close, mode="markers", name=f"Anomaly ({d.lower()})",
            marker=dict(color=col, size=12, symbol=sym, line=dict(width=2, color="white")),
            customdata=s[["ret", "vol_z", "method"]],
            hovertemplate="%{x|%d %b %Y}<br>Return %{customdata[0]:+.2%}"
                          "<br>Volume z %{customdata[1]:.1f}<br>%{customdata[2]}<extra></extra>"))
    fig.update_layout(title=f"{pick} · price with flagged days", hovermode="closest")
    st.plotly_chart(style(fig, 420), width="stretch")

    st.dataframe(
        an[["date", "ticker", "sector", "ret", "ret_z", "vol_z", "method", "direction", "severity"]],
        hide_index=True, width="stretch",
        column_config={
            "ret": st.column_config.NumberColumn("Return", format="percent"),
            "ret_z": st.column_config.NumberColumn("Return z", format="%.1f"),
            "vol_z": st.column_config.NumberColumn("Volume z", format="%.1f"),
            "severity": st.column_config.NumberColumn("Severity", format="%.1f"),
        })
    st.download_button("Download anomalies CSV", an.to_csv(index=False),
                       "anomalies.csv", "text/csv")
