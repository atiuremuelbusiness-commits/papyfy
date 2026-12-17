"""Phase 4 — Holdout final (2023-01-01 → fin des données), système FIGÉ.
Exécuté une seule fois ; inclut les variantes de stress (coûts x2, x3, spreads variables)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from quantbot.backtest.metrics import summarize, yearly_returns  # noqa: E402
from quantbot.backtest.runner import run_backtest, v1_system  # noqa: E402
from quantbot.backtest.trials import log_trial  # noqa: E402
from quantbot.config import load_config  # noqa: E402


def main():
    cfg = load_config()
    s, e = cfg["periods"]["holdout_start"], "2026-11-30"
    scen = {"base": dict(cost_mult=1.0), "costs_x2": dict(cost_mult=2.0),
            "costs_x3": dict(cost_mult=3.0), "variable_spread": dict(cost_mult=1.0, variable_spread=True),
            "var_spread_x2": dict(cost_mult=2.0, variable_spread=True)}
    rows, out = [], ROOT / "results"
    for name, kw in scen.items():
        r = run_backtest(v1_system(), s, e, **kw)
        m = summarize(r.equity, r.trades)
        log_trial("holdout", f"final_{name}", {}, f"{s}:{e}", m)
        yr = yearly_returns(r.equity)
        rows.append({"scenario": name, **{k: m.get(k) for k in (
            "total_return", "cagr", "sharpe", "sortino", "max_dd", "max_dd_days", "profit_factor",
            "win_rate", "expectancy_R", "expectancy", "n_trades", "costs_paid", "funding_paid")},
            "yearly": json.dumps({int(k.year): round(v, 4) for k, v in yr.items()}),
            "rejected": json.dumps(r.rejected), "risk_events": len(r.risk_events)})
        print(rows[-1], flush=True)
        if name == "base":
            r.trades.to_csv(out / "holdout_trades.csv.gz", index=False)
            r.equity.resample("D").last().to_csv(out / "holdout_equity.csv.gz")
            by = r.trades.groupby("strategy")["pnl"].agg(["count", "sum", "mean"])
            by["pf"] = r.trades.groupby("strategy")["pnl"].apply(lambda p: p[p > 0].sum() / -p[p <= 0].sum())
            print(by)
            print(r.trades.groupby("symbol")["pnl"].sum().round(0))
            print(r.trades.groupby("side")["pnl"].agg(["count", "sum"]))
            print("risk events:", r.risk_events)
    pd.DataFrame(rows).to_csv(out / "holdout_summary.csv", index=False)


if __name__ == "__main__":
    main()
