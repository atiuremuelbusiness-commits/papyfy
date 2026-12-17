"""Chargement des données + exécution d'un backtest configuré."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from quantbot.config import ROOT, load_config
from quantbot.data.macro import load_macro
from quantbot.execution.costs import CostModel
from quantbot.execution.engine import Engine
from quantbot.macro.calendar import blackout_mask
from quantbot.macro.regime import classify, regime_hourly

DATA = ROOT / "data"


@lru_cache(maxsize=1)
def load_market(symbols: tuple) -> tuple[dict, dict]:
    data, fund = {}, {}
    for s in symbols:
        k = pd.read_csv(DATA / f"{s}_1h.csv.gz", index_col=0, parse_dates=True)
        # horodatages ISO hétérogènes ; maintenance Binance 02/2018 : bougies décalées
        # de 28 min -> ré-alignées sur l'heure (doublons éventuels : la dernière gagne)
        k.index = pd.to_datetime(k.index, utc=True, format="ISO8601").floor("h")
        k = k[~k.index.duplicated(keep="last")].sort_index()
        # contrôle qualité : bougies invalides retirées
        bad = (k["high"] < k[["open", "close"]].max(axis=1)) | (k["low"] > k[["open", "close"]].min(axis=1)) | (k["close"] <= 0)
        data[s] = k[~bad]
        f = pd.read_csv(DATA / f"{s}_funding.csv.gz", index_col=0, parse_dates=True).iloc[:, 0]
        f.index = pd.to_datetime(f.index, utc=True, format="ISO8601").floor("h")
        f = f[~f.index.duplicated(keep="last")]
        fund[s] = f
    return data, fund


def macro_multipliers(index: pd.DatetimeIndex, cfg: dict) -> dict:
    mc = cfg["macro"]
    reg = classify(load_macro(DATA), mc["vix_uncertain"], mc["vix_jump"])
    r = regime_hourly(reg, index).values
    ml = np.array([mc["multipliers"][x]["long"] for x in r])
    ms = np.array([mc["multipliers"][x]["short"] for x in r])
    return {"long": ml, "short": ms, "regime": r}


def run_backtest(strategies, start, end, cfg=None, cost_mult=1.0, variable_spread=False,
                 use_macro=None, use_blackout=None, symbols=None, risk_overrides=None,
                 signal_cache=None, macro_cfg=None):
    cfg = cfg or load_config()
    symbols = tuple(symbols or cfg["universe"])
    data, fund = load_market(symbols)
    data = {s: data[s] for s in symbols}
    risk = dict(cfg["risk"], **(risk_overrides or {}))
    costs = CostModel.from_cfg(cfg["costs"], multiplier=cost_mult, variable_spread=variable_spread)
    use_macro = cfg["macro"]["enabled"] if use_macro is None else use_macro
    use_blackout = cfg["macro"].get("event_blackout", False) if use_blackout is None else use_blackout
    eng = Engine(data, fund, strategies, risk, costs, start, end, signal_cache=signal_cache)
    if use_macro:
        c2 = dict(cfg)
        if macro_cfg:
            c2 = dict(cfg, macro=dict(cfg["macro"], **macro_cfg))
        eng.__dict__.update(_macro_arrays(eng.index, c2))
    if use_blackout:
        bm = blackout_mask(eng.index, cfg["macro"]["event_blackout_hours"], ROOT / "config" / "events.csv")
        eng.blackout = bm.values
    return eng.run()


V1_STRATEGIES = ["donchian_trend", "tsmom", "squeeze_breakout"]


def final_system(cfg=None, params=None, strategies=None):
    """Instancie le système configuré (config: system), ou V1 si demandé."""
    import json
    from quantbot.strategies.registry import FACTORIES
    cfg = cfg or load_config()
    names = strategies or cfg["system"]["strategies"]
    params = params or json.load(open(ROOT / cfg["system"]["params_file"]))
    params = {k: v for k, v in params.items() if not k.startswith("_")}
    return [FACTORIES[n](**params[n]) for n in names]


def v1_system(params=None):
    """Système V1 figé au 2022-12-31 (celui évalué sur le holdout)."""
    import json
    params = params or json.load(open(ROOT / "config" / "frozen_params.json"))
    return final_system(params=params, strategies=V1_STRATEGIES)


def _macro_arrays(index, cfg):
    m = macro_multipliers(index, cfg)
    return {"mult_long": m["long"], "mult_short": m["short"], "regime": m["regime"]}
