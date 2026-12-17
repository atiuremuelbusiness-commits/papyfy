"""Phase 1 — étude comparative des familles de stratégies sur l'IN-SAMPLE uniquement.

Critères (docs/PROTOCOL.md §4, évalués avec coûts x2) :
 ≥150 trades, PF ≥ 1.15, espérance > 0, Sharpe ≥ 0.6, ≥3/5 années positives,
 ≥4/6 actifs positifs.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from quantbot.backtest.metrics import summarize, yearly_returns  # noqa: E402
from quantbot.backtest.runner import run_backtest  # noqa: E402
from quantbot.backtest.trials import log_trial  # noqa: E402
from quantbot.config import load_config  # noqa: E402
from quantbot.strategies.meanrev import (BollingerRangeReversion, RSI2MeanReversion,  # noqa: E402
                                         VWAPReversion)
from quantbot.strategies.smc import SMCBreakRetest  # noqa: E402
from quantbot.strategies.trend import DonchianTrend, SqueezeBreakout, TimeSeriesMomentum  # noqa: E402

CANDIDATES = [DonchianTrend(), TimeSeriesMomentum(), SqueezeBreakout(), SMCBreakRetest(),
              RSI2MeanReversion(), BollingerRangeReversion(), VWAPReversion()]


def evaluate(strat, start, end, cost_mult, tag):
    r = run_backtest([strat], start, end, cost_mult=cost_mult, use_macro=False)
    m = summarize(r.equity, r.trades)
    yr = yearly_returns(r.equity)
    per_asset = r.trades.groupby("symbol")["pnl"].sum() if len(r.trades) else pd.Series(dtype=float)
    m["years_pos"] = int((yr > 0).sum())
    m["n_years"] = len(yr)
    m["assets_pos"] = int((per_asset > 0).sum())
    m["yearly"] = {int(k.year): round(v, 4) for k, v in yr.items()}
    m["per_asset"] = per_asset.round(0).to_dict()
    log_trial(tag, strat.name, strat.params, f"{start}:{end}:x{cost_mult}", m)
    return m, r


def passes(m):
    return {
        "trades>=150": m["n_trades"] >= 150,
        "PF>=1.15": m.get("profit_factor", 0) >= 1.15,
        "E>0": m.get("expectancy", 0) > 0,
        "Sharpe>=0.6": m["sharpe"] >= 0.6,
        "years>=3/5": m["years_pos"] >= 3,
        "assets>=4/6": m["assets_pos"] >= 4,
    }


def main():
    cfg = load_config()
    s, e = cfg["periods"]["start"], cfg["periods"]["in_sample_end"]
    rows, lines = [], ["# Phase 1 — Étude comparative (in-sample 2018-2022, sans filtre macro)\n",
                       "Paramètres par défaut a priori (littérature), aucun réglage sur les données.\n"]
    for strat in CANDIDATES:
        m1, _ = evaluate(strat, s, e, 1.0, "phase1")
        m2, r2 = evaluate(strat, s, e, 2.0, "phase1")
        ok = passes(m2)
        rows.append({"strategy": strat.name, "tf": strat.timeframe,
                     "sharpe_x1": m1["sharpe"], "sharpe_x2": m2["sharpe"],
                     "ret_x1": m1["total_return"], "ret_x2": m2["total_return"],
                     "maxdd_x2": m2["max_dd"], "pf_x2": m2.get("profit_factor"),
                     "win_x2": m2.get("win_rate"), "expR_x2": m2.get("expectancy_R"),
                     "trades": m2["n_trades"], "years_pos": f'{m2["years_pos"]}/{m2["n_years"]}',
                     "assets_pos": f'{m2["assets_pos"]}/6', "costs_x2": m2.get("costs_paid", 0),
                     "funding_x2": m2.get("funding_paid", 0),
                     "PASS": all(ok.values()),
                     "failed": ", ".join(k for k, v in ok.items() if not v)})
        lines.append(f"\n## {strat.name} ({strat.timeframe})\n- params : `{strat.params}`\n"
                     f"- coûts x2 — années : {m2['yearly']}\n- P&L par actif : {m2['per_asset']}\n"
                     f"- rejets d'entrée (risk manager) : {r2.rejected}\n")
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    out = ROOT / "results"
    df.to_csv(out / "phase1_comparison.csv", index=False)
    fmt = df.copy()
    for c in ("ret_x1", "ret_x2", "maxdd_x2", "win_x2"):
        fmt[c] = (fmt[c] * 100).map("{:.1f}%".format)
    for c in ("sharpe_x1", "sharpe_x2", "pf_x2", "expR_x2"):
        fmt[c] = fmt[c].map("{:.2f}".format)
    for c in ("costs_x2", "funding_x2"):
        fmt[c] = fmt[c].map("{:,.0f}".format)
    lines.insert(2, "\n" + fmt.to_markdown(index=False) + "\n")
    (out / "phase1_comparison.md").write_text("".join(lines))


if __name__ == "__main__":
    main()
