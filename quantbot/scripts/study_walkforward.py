"""Phase 3 — Walk-forward.

  python scripts/study_walkforward.py is         # segments test 2020-2022 (décisions)
  python scripts/study_walkforward.py continued  # segments test 2023-2026 (production simulée)

Dans chaque segment : choix des paramètres de chaque stratégie sur les 24 mois
précédents (coûts x2, sans macro), puis test sur les 6 mois suivants de :
chaque stratégie seule, ensemble à 2 et à 3, avec et sans filtre macro.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from quantbot.backtest.metrics import summarize  # noqa: E402
from quantbot.backtest.runner import run_backtest  # noqa: E402
from quantbot.backtest.walkforward import chain, folds, select  # noqa: E402
from quantbot.strategies.registry import FACTORIES, GRIDS  # noqa: E402

ENSEMBLE_RISK = {"risk_per_trade": 0.005, "max_positions": 6, "max_same_direction": 4}
VARIANTS = {
    "donchian_trend": ["donchian_trend"],
    "tsmom": ["tsmom"],
    "squeeze_breakout": ["squeeze_breakout"],
    "ens2": ["donchian_trend", "tsmom"],
    "ens3": ["donchian_trend", "tsmom", "squeeze_breakout"],
}


def main(phase: str):
    if phase == "is":
        fl = [f for f in folds("2018-01-01", "2022-12-31") if f[3] <= pd.Timestamp("2022-12-31")]
    else:
        fl = [f for f in folds("2018-01-01", "2026-11-30") if f[2] >= pd.Timestamp("2023-01-01")]
    cache: dict = {}
    seg = {f"{v}|{mac}": [] for v in VARIANTS for mac in ("nomacro", "macro")}
    trades = {k: [] for k in seg}
    chosen = []
    for tr_s, tr_e, te_s, te_e in fl:
        params = {}
        for name, grid in GRIDS.items():
            best, tab = select(grid, tr_s, tr_e, 2.0, cache, False, f"wf_{phase}")
            params[name] = best
        chosen.append({"train": f"{tr_s.date()}→{tr_e.date()}", "test": f"{te_s.date()}→{te_e.date()}",
                       **{k: json.dumps(v) for k, v in params.items()}})
        print(chosen[-1], flush=True)
        for v, members in VARIANTS.items():
            strats = [FACTORIES[m](**params[m]) for m in members]
            ro = ENSEMBLE_RISK if len(members) > 1 else None
            for mac in ("nomacro", "macro"):
                r = run_backtest(strats, te_s.date(), te_e.date(), cost_mult=1.0,
                                 use_macro=(mac == "macro"), risk_overrides=ro, signal_cache=cache)
                seg[f"{v}|{mac}"].append(r.equity)
                if len(r.trades):
                    trades[f"{v}|{mac}"].append(r.trades.assign(fold=str(te_s.date())))
    out = ROOT / "results"
    pd.DataFrame(chosen).to_csv(out / f"wf_{phase}_params.csv", index=False)
    rows = []
    curves = {}
    for k, eqs in seg.items():
        eq = chain(eqs)
        tr = pd.concat(trades[k]) if trades[k] else pd.DataFrame()
        m = summarize(eq, tr)
        seg_ret = [e.iloc[-1] / e.iloc[0] - 1 for e in eqs]
        v, mac = k.split("|")
        rows.append({"variant": v, "macro": mac, "sharpe": m["sharpe"], "sortino": m["sortino"],
                     "total_return": m["total_return"], "cagr": m["cagr"], "max_dd": m["max_dd"],
                     "pf": m.get("profit_factor"), "win": m.get("win_rate"),
                     "expR": m.get("expectancy_R"), "trades": m["n_trades"],
                     "segments_pos": f"{sum(x > 0 for x in seg_ret)}/{len(seg_ret)}",
                     "segment_returns": [round(x, 3) for x in seg_ret]})
        curves[k] = eq
        if len(tr):
            tr.to_csv(out / f"wf_{phase}_trades_{v}_{mac}.csv.gz", index=False)
    df = pd.DataFrame(rows)
    df.to_csv(out / f"wf_{phase}_summary.csv", index=False)
    pd.DataFrame(curves).resample("D").last().to_csv(out / f"wf_{phase}_equity.csv.gz")
    print(df.drop(columns=["segment_returns"]).round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "is")
