"""Tests d'intégrité : anti-lookahead, comptabilité, conventions d'exécution."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantbot.execution.costs import CostModel  # noqa: E402
from quantbot.execution.engine import Engine  # noqa: E402
from quantbot.features.structure import confirmed_swings, market_structure  # noqa: E402
from quantbot.strategies.base import Strategy  # noqa: E402
from quantbot.strategies.meanrev import (BollingerRangeReversion, RSI2MeanReversion,  # noqa: E402
                                         VWAPReversion)
from quantbot.strategies.smc import SMCBreakRetest  # noqa: E402
from quantbot.strategies.trend import DonchianTrend, SqueezeBreakout, TimeSeriesMomentum  # noqa: E402

RISK = dict(risk_per_trade=0.01, max_positions=10, max_position_leverage=2.0,
            max_gross_leverage=5.0, max_same_direction=10, daily_loss_limit=0.5,
            max_drawdown_kill=0.9, dd_throttle=[], max_spread_mult=1e9,
            max_bar_range_atr=1e9, initial_equity=100000)


def synthetic(n=24 * 400, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", periods=n, freq="h", tz="UTC")
    r = rng.normal(0, 0.01, n) + 0.0002 * np.sin(np.arange(n) / 500)
    c = 100 * np.exp(np.cumsum(r))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.005, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 0.005, n))
    v = rng.uniform(100, 200, n)
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c, "volume": v,
                         "quote_volume": v * c, "trades": v, "taker_buy_base": v * rng.uniform(0.3, 0.7, n)},
                        index=idx)


ALL = [DonchianTrend(params={"n_entry": 60, "n_exit": 30, "ema": 300, "atr_n": 14, "stop_atr": 4}),
       TimeSeriesMomentum(), SqueezeBreakout(), RSI2MeanReversion(), BollingerRangeReversion(),
       VWAPReversion(), SMCBreakRetest(params={"swing_n": 3, "ema": 300, "tp_r": 2.5, "max_risk_atr": 6})]


@pytest.mark.parametrize("strat", ALL, ids=lambda s: s.name)
def test_no_lookahead(strat):
    """Modifier les données APRÈS t ne doit changer aucun signal disponible avant t."""
    df = synthetic()
    cut = df.index[len(df) * 2 // 3]
    a = strat.signals(df)
    df2 = df.copy()
    after = df2.index > cut
    df2.loc[after, ["open", "high", "low", "close"]] *= 1.5
    b = strat.signals(df2)
    # une ligne n'est utilisable qu'à la clôture de sa bougie
    from quantbot.execution.engine import TF_DELTA
    usable = a.index + TF_DELTA[strat.timeframe] <= cut + pd.Timedelta(hours=1)
    pd.testing.assert_frame_equal(a[usable], b.reindex(a.index)[usable], check_dtype=False)


def test_swings_confirmed_late():
    df = synthetic(500)
    sw = confirmed_swings(df, 3)
    i = sw["swing_high_idx"].values
    t = np.arange(len(df))
    assert np.all((i < 0) | (t - i >= 3))   # un pivot n'est connu que 3 bougies après


def test_structure_runs():
    ms = market_structure(synthetic(2000), 3)
    assert set(np.unique(ms["trend"])) <= {-1, 0, 1}


def test_accounting_reconciles():
    df = synthetic()
    costs = CostModel(funding=True, default_funding_8h=0.0001)
    eng = Engine({"X": df}, {"X": pd.Series(dtype=float)}, [RSI2MeanReversion()], RISK, costs)
    res = eng.run()
    tr = res.trades
    assert len(tr) > 20
    # positions ouvertes en fin de test : on ne compare que si tout est fermé
    last_exit = tr["exit_time"].max()
    eq_at = res.equity.loc[last_exit]
    expected = 100000 + tr["pnl"].sum()
    open_at_end = abs(eq_at - expected) / expected
    assert open_at_end < 1e-9   # une seule poche : à la dernière sortie, tout est en cash


class _Fixed(Strategy):
    """Stratégie test : achète à la bougie k avec stop et objectif donnés."""
    def __init__(self, k, stop, tp):
        super().__init__(name="fixed", timeframe="1h")
        self.k, self.s, self.t = k, stop, tp

    def compute(self, df):
        out = pd.DataFrame(index=df.index)
        out["long_entry"] = False
        out.iloc[self.k, out.columns.get_loc("long_entry")] = True
        out["stop_long"], out["tp_long"], out["atr"] = self.s, self.t, 1.0
        return out


def test_stop_wins_when_both_hit():
    idx = pd.date_range("2021-01-01", periods=5, freq="h", tz="UTC")
    df = pd.DataFrame({"open": [100, 100, 100, 100, 100], "high": [101, 101, 101, 120, 101],
                       "low": [99, 99, 99, 80, 99], "close": [100] * 5, "volume": 1.0,
                       "quote_volume": 1.0, "trades": 1.0, "taker_buy_base": 0.5}, index=idx)
    costs = CostModel(commission_bps=0, maker_bps=0, slippage_bps=0, half_spread_bps=0, funding=False)
    eng = Engine({"X": df}, {}, [_Fixed(1, 95.0, 110.0)], RISK, costs)
    tr = eng.run().trades
    assert len(tr) == 1 and tr.iloc[0]["reason"] == "stop" and tr.iloc[0]["exit"] == 95.0


def test_signal_cache_respects_allow_short():
    """Régression : le cache de signaux doit distinguer long-only et long/short."""
    df = synthetic()
    costs = CostModel(funding=False)
    cache = {}
    a = DonchianTrend(params={"n_entry": 60, "n_exit": 30, "ema": 300, "atr_n": 14, "stop_atr": 4})
    b = DonchianTrend(params=dict(a.params))
    b.allow_short = False
    ta = Engine({"X": df}, {}, [a], RISK, costs, signal_cache=cache).run().trades
    tb = Engine({"X": df}, {}, [b], RISK, costs, signal_cache=cache).run().trades
    assert (ta.side == "short").any() and not (tb.side == "short").any()
