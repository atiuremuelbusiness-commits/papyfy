"""Phase 5 — Robustesse : Monte-Carlo, Deflated Sharpe, régimes, drawdowns,
sensibilité ±25 % des paramètres, benchmarks."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantbot.backtest.metrics import daily_returns, deflated_sharpe, summarize  # noqa: E402
from quantbot.backtest.montecarlo import block_bootstrap_sharpe, bootstrap_trades, trade_returns  # noqa: E402
from quantbot.backtest.runner import load_market, run_backtest, v1_system  # noqa: E402
from quantbot.backtest.trials import log_trial, trials  # noqa: E402
from quantbot.config import load_config  # noqa: E402
from quantbot.data.macro import load_macro  # noqa: E402
from quantbot.macro.regime import classify  # noqa: E402

OUT = ROOT / "results"
HS, HE = "2023-01-01", "2026-11-30"


def load_eq(path):
    s = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0]
    s.index = pd.to_datetime(s.index, utc=True)
    return s


def drawdown_table(eq: pd.Series, trades: pd.DataFrame, top=5):
    d = eq.resample("D").last().dropna()
    peak = d.cummax()
    dd = d / peak - 1
    rows, i = [], 0
    vals = dd.values
    while i < len(vals):
        if vals[i] < 0:
            j = i
            while j < len(vals) and vals[j] < 0:
                j += 1
            seg = dd.iloc[i:j]
            trough = seg.idxmin()
            start, end = dd.index[i - 1] if i else dd.index[i], (dd.index[j] if j < len(vals) else None)
            t = trades[(pd.to_datetime(trades.exit_time, utc=True) >= start) &
                       (pd.to_datetime(trades.exit_time, utc=True) <= trough)]
            rows.append({"start": start.date(), "trough": trough.date(),
                         "recovery": end.date() if end is not None else "non récupéré",
                         "depth": -seg.min(), "days": (j - i),
                         "worst_strategy": t.groupby("strategy").pnl.sum().idxmin() if len(t) else "",
                         "worst_symbol": t.groupby("symbol").pnl.sum().idxmin() if len(t) else "",
                         "short_pnl_share": float(t[t.side == "short"].pnl.sum() / t.pnl.sum()) if len(t) and t.pnl.sum() != 0 else np.nan})
            i = j
        else:
            i += 1
    return pd.DataFrame(rows).sort_values("depth", ascending=False).head(top)


def market_regimes(index):
    data, _ = load_market(tuple(load_config()["universe"]))
    btc = data["BTCUSDT"]["close"].resample("D").last()
    sma = btc.rolling(200).mean()
    slope = sma.diff(20)
    trend = np.where((btc > sma) & (slope > 0), "bull", np.where((btc < sma) & (slope < 0), "bear", "range"))
    vol = btc.pct_change().rolling(30).std()
    volr = np.where(vol > vol.expanding(365).median(), "high_vol", "low_vol")
    df = pd.DataFrame({"trend": trend, "vol": volr}, index=btc.index).shift(1)  # connu la veille
    return df.reindex(index)


def main():
    cfg = load_config()
    rep = {}
    # ---------- Holdout : Monte-Carlo ----------------------------------------
    ht = pd.read_csv(OUT / "holdout_trades.csv.gz")
    heq = load_eq(OUT / "holdout_equity.csv.gz")
    heq_h = heq.copy()
    tr = trade_returns(ht, heq_h)
    rep["mc_holdout_trades"] = bootstrap_trades(tr)
    hd = daily_returns(heq)
    rep["mc_holdout_sharpe"] = block_bootstrap_sharpe(hd)
    # ---------- Deflated Sharpe ----------------------------------------------
    T = trials()
    srs = T["sharpe"].astype(float)
    srs = srs[np.isfinite(srs)]
    mh = summarize(heq, ht)
    rep["dsr"] = {"n_trials": int(len(T)), "sr_trials_std": float(srs.std()),
                  "holdout_sharpe": mh["sharpe"],
                  "DSR_holdout": deflated_sharpe(mh["sharpe"], mh["n_days"], mh["skew"], mh["kurt"],
                                                 len(T), float(srs.std())),
                  "PSR_holdout_single_trial": deflated_sharpe(mh["sharpe"], mh["n_days"], mh["skew"],
                                                              mh["kurt"], 1, 0.0)}
    # ---------- Régimes de marché et macro (holdout + WF IS) ------------------
    wf = pd.read_csv(OUT / "wf_is_equity.csv.gz", index_col=0, parse_dates=True)["ens3|macro"]
    wf.index = pd.to_datetime(wf.index, utc=True)
    daily = pd.concat([wf.pct_change().dropna(), hd])
    daily = daily[~daily.index.duplicated()]
    reg = market_regimes(daily.index)
    mreg = classify(load_macro(ROOT / "data"))["regime"].reindex(daily.index)
    rows = []
    for col, lab in ((reg["trend"], "tendance BTC"), (reg["vol"], "volatilité"), (mreg, "macro")):
        for k, g in daily.groupby(col):
            rows.append({"axe": lab, "régime": k, "jours": len(g),
                         "rendement_annualisé": g.mean() * 365,
                         "sharpe": g.mean() / g.std() * np.sqrt(365) if g.std() > 0 else np.nan})
    rep["regimes"] = rows
    # ---------- Drawdowns -----------------------------------------------------
    rep["drawdowns_holdout"] = drawdown_table(heq, ht).to_dict("records")
    # ---------- Sensibilité ±25 % (IS et holdout) -----------------------------
    base = json.load(open(ROOT / "config" / "frozen_params.json"))
    pert = []
    for strat, params in base.items():
        for k, v in params.items():
            for f in (0.75, 1.25):
                p = json.loads(json.dumps(base))
                nv = v * f
                p[strat][k] = int(round(nv)) if isinstance(v, int) else round(nv, 4)
                for per, (s, e) in {"IS": ("2018-01-01", "2022-12-31"), "holdout": (HS, HE)}.items():
                    r = run_backtest(v1_system(p), s, e)
                    m = summarize(r.equity, r.trades)
                    log_trial("sensitivity", f"{strat}.{k}x{f}", p[strat], per, m)
                    pert.append({"param": f"{strat}.{k}", "factor": f, "value": p[strat][k],
                                 "period": per, "sharpe": m["sharpe"], "ret": m["total_return"],
                                 "max_dd": m["max_dd"], "pf": m.get("profit_factor")})
    for per, (s, e) in {"IS": ("2018-01-01", "2022-12-31"), "holdout": (HS, HE)}.items():
        r = run_backtest(v1_system(), s, e)
        m = summarize(r.equity, r.trades)
        pert.append({"param": "BASE", "factor": 1.0, "value": None, "period": per, "sharpe": m["sharpe"],
                     "ret": m["total_return"], "max_dd": m["max_dd"], "pf": m.get("profit_factor")})
    rep["sensitivity"] = pert
    # ---------- Benchmarks ----------------------------------------------------
    data, _ = load_market(tuple(cfg["universe"]))
    closes = pd.DataFrame({s: d["close"].resample("D").last() for s, d in data.items()})
    bench = {}
    for per, (s, e) in {"WF_IS_2020_2022": ("2020-01-01", "2022-12-31"), "holdout": (HS, HE)}.items():
        c = closes.loc[s:e]
        for name, ser in {"BTC buy&hold": c["BTCUSDT"],
                          "panier équipondéré": (c.pct_change().mean(axis=1).fillna(0) + 1).cumprod()}.items():
            ser = ser.dropna()
            r = ser.pct_change().dropna()
            bench[f"{per} | {name}"] = {"total_return": float(ser.iloc[-1] / ser.iloc[0] - 1),
                                        "sharpe": float(r.mean() / r.std() * np.sqrt(365)),
                                        "max_dd": float((1 - ser / ser.cummax()).max())}
    rep["benchmarks"] = bench
    json.dump(rep, open(OUT / "robustness.json", "w"), indent=2, default=str)
    for k, v in rep.items():
        print(f"== {k}")
        print(pd.DataFrame(v).round(3).to_string() if isinstance(v, list) else json.dumps(v, indent=1, default=str))


if __name__ == "__main__":
    main()
