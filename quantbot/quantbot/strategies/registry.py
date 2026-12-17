"""Fabriques paramétrées des stratégies retenues + grilles walk-forward (3x3)."""
from __future__ import annotations

from quantbot.backtest.walkforward import Grid
from quantbot.strategies.trend import DonchianTrend, SqueezeBreakout, TimeSeriesMomentum


def donchian(n_entry=120, k=5.0):
    return DonchianTrend(params={"n_entry": n_entry, "n_exit": n_entry // 2, "ema": 1200,
                                 "atr_n": 14, "stop_atr": k}, trail_atr=k)


def tsmom(lookback=28, k=3.0):
    return TimeSeriesMomentum(params={"lookback": lookback, "fast": 7, "atr_n": 20,
                                      "stop_atr": k}, trail_atr=k)


def squeeze(pct=0.2, trail=3.5):
    return SqueezeBreakout(params={"bb_n": 20, "pct_win": 180, "pct": pct, "brk_n": 20,
                                   "atr_n": 14, "stop_atr": 2.5}, trail_atr=trail, be_r=1.0)


GRIDS = {
    "donchian_trend": Grid("donchian_trend", donchian, {"n_entry": [60, 120, 180], "k": [4.0, 5.0, 6.0]}),
    "tsmom": Grid("tsmom", tsmom, {"lookback": [14, 28, 56], "k": [2.5, 3.0, 4.0]}),
    "squeeze_breakout": Grid("squeeze_breakout", squeeze, {"pct": [0.1, 0.2, 0.3], "trail": [3.0, 3.5, 4.5]}),
}
FACTORIES = {"donchian_trend": donchian, "tsmom": tsmom, "squeeze_breakout": squeeze}
