"""Familles Trend Following / Momentum / Volatilité."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quantbot.features import indicators as ind
from quantbot.strategies.base import Strategy


@dataclass
class DonchianTrend(Strategy):
    """Cassure du canal de Donchian (turtle-like) filtrée par la tendance longue.
    Entrée : clôture > plus haut des N bougies précédentes et clôture > EMA longue.
    Stop initial k*ATR, trailing chandelier, sortie sur canal opposé N/2."""
    name: str = "donchian_trend"
    timeframe: str = "4h"
    params: dict = field(default_factory=lambda: {"n_entry": 120, "n_exit": 60,
                                                  "ema": 1200, "atr_n": 14, "stop_atr": 5.0})
    trail_atr: float | None = 5.0

    def compute(self, df):
        hi, lo = ind.donchian(df, self.p("n_entry"))
        xhi, xlo = ind.donchian(df, self.p("n_exit"))
        e = ind.ema(df["close"], self.p("ema"))
        a = ind.atr(df, self.p("atr_n"))
        c = df["close"]
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": (c > hi) & (c > e),
            "short_entry": (c < lo) & (c < e),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "exit_long": c < xlo, "exit_short": c > xhi, "atr": a,
        }, index=df.index)


@dataclass
class TimeSeriesMomentum(Strategy):
    """Momentum temporel (Moskowitz, Ooi & Pedersen 2012) sur données journalières :
    position dans le sens du rendement des L derniers jours, confirmée par un
    horizon court ; sortie quand le signal s'inverse."""
    name: str = "tsmom"
    timeframe: str = "1D"
    params: dict = field(default_factory=lambda: {"lookback": 28, "fast": 7, "atr_n": 20,
                                                  "stop_atr": 3.0})
    trail_atr: float | None = 3.0

    def compute(self, df):
        c = df["close"]
        r_l = c.pct_change(self.p("lookback"))
        r_f = c.pct_change(self.p("fast"))
        a = ind.atr(df, self.p("atr_n"))
        sig = np.sign(r_l).where(np.sign(r_l) == np.sign(r_f), 0)
        prev = sig.shift().fillna(0)
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": (sig > 0) & (prev <= 0), "short_entry": (sig < 0) & (prev >= 0),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "exit_long": r_l < 0, "exit_short": r_l > 0, "atr": a,
        }, index=df.index)


@dataclass
class SqueezeBreakout(Strategy):
    """Compression de volatilité (largeur de Bollinger dans son 20e centile) puis
    cassure du range : régime de volatilité -> expansion."""
    name: str = "squeeze_breakout"
    timeframe: str = "4h"
    params: dict = field(default_factory=lambda: {"bb_n": 20, "pct_win": 180, "pct": 0.2,
                                                  "brk_n": 20, "atr_n": 14, "stop_atr": 2.5})
    trail_atr: float | None = 3.5
    be_r: float | None = 1.0

    def compute(self, df):
        c = df["close"]
        m, up, lo = ind.bollinger(c, self.p("bb_n"), 2.0)
        width = (up - lo) / m
        rank = width.rolling(self.p("pct_win")).rank(pct=True)
        squeezed = (rank.shift() < self.p("pct")).rolling(6).max().astype(bool)
        hi, lo_ = ind.donchian(df, self.p("brk_n"))
        a = ind.atr(df, self.p("atr_n"))
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": squeezed & (c > hi), "short_entry": squeezed & (c < lo_),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "exit_long": c < m - 2 * (up - m) / 2, "exit_short": c > m + 2 * (up - m) / 2,
            "atr": a,
        }, index=df.index)
