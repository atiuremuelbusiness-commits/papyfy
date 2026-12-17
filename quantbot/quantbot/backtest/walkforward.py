"""Validation walk-forward avec sélection « plateau » des paramètres."""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantbot.backtest.metrics import summarize
from quantbot.backtest.runner import run_backtest
from quantbot.backtest.trials import log_trial


@dataclass
class Grid:
    name: str
    factory: callable          # factory(**params) -> Strategy
    space: dict                # {param: [valeurs ordonnées]}

    def combos(self):
        keys = list(self.space)
        return [dict(zip(keys, v)) for v in itertools.product(*self.space.values())], keys

    def neighbors(self, combo: dict) -> list[dict]:
        out = []
        for k, vals in self.space.items():
            j = vals.index(combo[k])
            for d in (-1, 1):
                if 0 <= j + d < len(vals):
                    out.append(dict(combo, **{k: vals[j + d]}))
        return out


def folds(start: str, end: str, train_m: int = 24, test_m: int = 6):
    t0 = pd.Timestamp(start)
    out = []
    while True:
        tr_s, tr_e = t0, t0 + pd.DateOffset(months=train_m) - pd.Timedelta(days=1)
        te_s = tr_e + pd.Timedelta(days=1)
        te_e = te_s + pd.DateOffset(months=test_m) - pd.Timedelta(days=1)
        if te_s > pd.Timestamp(end):
            break
        out.append((tr_s, tr_e, te_s, min(te_e, pd.Timestamp(end))))
        t0 = t0 + pd.DateOffset(months=test_m)
    return out


def select(grid: Grid, tr_s, tr_e, cost_mult, cache, use_macro, tag) -> tuple[dict, pd.DataFrame]:
    combos, _ = grid.combos()
    score = {}
    for c in combos:
        r = run_backtest([grid.factory(**c)], tr_s.date(), tr_e.date(), cost_mult=cost_mult,
                         use_macro=use_macro, signal_cache=cache)
        m = summarize(r.equity, r.trades)
        log_trial(tag, grid.name, c, f"{tr_s.date()}:{tr_e.date()}:x{cost_mult}", m)
        score[repr(c)] = m["sharpe"]
    rows = []
    for c in combos:
        nb = [score[repr(n)] for n in grid.neighbors(c)]
        rows.append({**c, "sharpe": score[repr(c)], "plateau": np.mean([score[repr(c)]] + nb)})
    tab = pd.DataFrame(rows)
    best = combos[int(tab["plateau"].values.argmax())]
    return best, tab


def chain(equities: list[pd.Series]) -> pd.Series:
    """Enchaîne les segments test (chacun repart du capital initial) en une courbe."""
    out, level = [], 1.0
    for e in equities:
        r = e / e.iloc[0]
        out.append(r * level)
        level = float(out[-1].iloc[-1])
    s = pd.concat(out)
    return s[~s.index.duplicated(keep="first")] * 100000
