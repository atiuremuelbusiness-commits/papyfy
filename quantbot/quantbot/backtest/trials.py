"""Journal de TOUS les essais réalisés (nécessaire au Deflated Sharpe Ratio :
le nombre d'essais et la dispersion de leurs Sharpe pénalisent le meilleur)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd

from quantbot.config import ROOT

LOG = ROOT / "results" / "trials.csv"


def log_trial(tag: str, strategy: str, params: dict, period: str, metrics: dict) -> None:
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tag": tag,
           "strategy": strategy, "params": json.dumps(params, sort_keys=True), "period": period,
           **{k: metrics.get(k) for k in ("sharpe", "total_return", "max_dd", "profit_factor",
                                          "n_trades", "expectancy_R")}}
    df = pd.DataFrame([row])
    df.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)


def trials() -> pd.DataFrame:
    return pd.read_csv(LOG) if LOG.exists() else pd.DataFrame()
