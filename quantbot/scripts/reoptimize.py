"""Ré-optimisation semestrielle (procédure de production validée en walk-forward).

Choisit, pour chaque stratégie du système, le point de grille au meilleur Sharpe
« plateau » sur les 24 derniers mois (coûts x2) et écrit config/live_params.json.
Usage : python scripts/reoptimize.py [--end 2026-11-30]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from quantbot.backtest.runner import load_market  # noqa: E402
from quantbot.backtest.walkforward import select  # noqa: E402
from quantbot.config import load_config  # noqa: E402
from quantbot.strategies.registry import GRIDS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", default=None)
    a = ap.parse_args()
    cfg = load_config()
    data, _ = load_market(tuple(cfg["universe"]))
    last = min(d.index[-1] for d in data.values()).tz_localize(None).normalize()
    end = pd.Timestamp(a.end) if a.end else last
    start = end - pd.DateOffset(months=24) + pd.Timedelta(days=1)
    out = {"_meta": {"train_start": str(start.date()), "train_end": str(end.date()),
                     "next_reoptimization": str((end + pd.DateOffset(months=6)).date()),
                     "procedure": "plateau Sharpe, coûts x2, grilles 3x3"}}
    cache: dict = {}
    for name in cfg["system"]["strategies"]:
        best, tab = select(GRIDS[name], start, end, 2.0, cache, False, "reoptimize")
        out[name] = best
        print(name, best)
        print(tab.round(3).to_string(index=False))
    path = ROOT / "config" / "live_params.json"
    path.write_text(json.dumps(out, indent=2))
    print("écrit :", path)


if __name__ == "__main__":
    main()
