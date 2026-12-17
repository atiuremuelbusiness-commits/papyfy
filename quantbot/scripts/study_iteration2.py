"""Itération 2 — hypothèses formées sur l'IS (voir CHANGELOG) :
  H1 long-only (les ventes perdaient déjà dans le walk-forward 2020-2022)
  H2 retrait de squeeze (coûts et sensibilité au trailing relevés avant le holdout)
Évaluation : walk-forward IS (propre) puis walk-forward 2023-2026 (CONTAMINÉ : ces
données ont déjà servi à juger V1 -> indicatif seulement, validation future requise)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from quantbot.backtest.metrics import summarize  # noqa: E402
from quantbot.backtest.runner import run_backtest  # noqa: E402
from quantbot.backtest.trials import log_trial  # noqa: E402
from quantbot.backtest.walkforward import chain  # noqa: E402
from quantbot.strategies.registry import FACTORIES  # noqa: E402

ER = {"risk_per_trade": 0.005, "max_positions": 6, "max_same_direction": 4}
V = {
    "V1_ens3_LS": (["donchian_trend", "tsmom", "squeeze_breakout"], True),
    "ens3_long": (["donchian_trend", "tsmom", "squeeze_breakout"], False),
    "ens2_LS": (["donchian_trend", "tsmom"], True),
    "V2_ens2_long": (["donchian_trend", "tsmom"], False),
    "donchian_long": (["donchian_trend"], False),
}


def run(phase):
    P = pd.read_csv(ROOT / "results" / f"wf_{phase}_params.csv")
    cache, rows, curves = {}, [], {}
    for v, (members, shorts) in V.items():
        for cm in (1.0, 2.0):
            eqs, trs = [], []
            for _, row in P.iterrows():
                te_s, te_e = row.test.split("→")
                strats = [FACTORIES[m](**json.loads(row[m])) for m in members]
                for s in strats:
                    s.allow_short = shorts
                r = run_backtest(strats, te_s, te_e, cost_mult=cm,
                                 risk_overrides=ER if len(members) > 1 else None, signal_cache=cache)
                eqs.append(r.equity)
                trs.append(r.trades)
            eq = chain(eqs)
            m = summarize(eq, pd.concat(trs))
            log_trial(f"iter2_wf_{phase}", v, {"shorts": shorts, "cost": cm}, phase, m)
            seg = [e.iloc[-1] / e.iloc[0] - 1 for e in eqs]
            rows.append({"phase": phase, "variant": v, "costs": f"x{cm:.0f}", "sharpe": m["sharpe"],
                         "total_return": m["total_return"], "max_dd": m["max_dd"],
                         "pf": m.get("profit_factor"), "trades": m["n_trades"],
                         "segments_pos": f"{sum(x > 0 for x in seg)}/{len(seg)}"})
            if cm == 1.0:
                curves[v] = eq
    pd.DataFrame(curves).resample("D").last().to_csv(ROOT / "results" / f"iter2_{phase}_equity.csv.gz")
    return rows


if __name__ == "__main__":
    rows = run("is") + run("continued")
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "results" / "iter2_summary.csv", index=False)
    print(df.round(3).to_string(index=False))
