"""Familles Mean Reversion / VWAP (court terme, 1h)."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from quantbot.features import indicators as ind
from quantbot.strategies.base import Strategy


@dataclass
class RSI2MeanReversion(Strategy):
    """RSI(2) de Connors : achat des excès de baisse dans une tendance haussière."""
    name: str = "rsi2_meanrev"
    timeframe: str = "1h"
    params: dict = field(default_factory=lambda: {"rsi_n": 2, "lo": 5, "hi": 95,
                                                  "trend": 800, "exit_sma": 5, "stop_atr": 2.5})
    time_stop_h: int | None = 24

    def compute(self, df):
        c = df["close"]
        r = ind.rsi(c, self.p("rsi_n"))
        t = ind.ema(c, self.p("trend"))
        s = ind.sma(c, self.p("exit_sma"))
        a = ind.atr(df, 14)
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": (r < self.p("lo")) & (c > t),
            "short_entry": (r > self.p("hi")) & (c < t),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "exit_long": c > s, "exit_short": c < s, "atr": a,
        }, index=df.index)


@dataclass
class BollingerRangeReversion(Strategy):
    """Retour à la moyenne des bandes de Bollinger, seulement en régime sans
    tendance (ADX faible)."""
    name: str = "bb_range_meanrev"
    timeframe: str = "1h"
    params: dict = field(default_factory=lambda: {"n": 20, "k": 2.5, "adx_max": 20,
                                                  "stop_atr": 2.0})
    time_stop_h: int | None = 24

    def compute(self, df):
        c = df["close"]
        m, up, lo = ind.bollinger(c, self.p("n"), self.p("k"))
        rng = ind.adx(df, 14) < self.p("adx_max")
        a = ind.atr(df, 14)
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": rng & (c < lo), "short_entry": rng & (c > up),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "tp_long": m, "tp_short": m,
            "exit_long": c >= m, "exit_short": c <= m, "atr": a,
        }, index=df.index)


@dataclass
class VWAPReversion(Strategy):
    """Écart extrême au VWAP journalier ancré (z-score pondéré par le volume),
    confirmé par un order-flow (delta acheteur/vendeur agressif) qui s'essouffle."""
    name: str = "vwap_reversion"
    timeframe: str = "1h"
    params: dict = field(default_factory=lambda: {"z": 2.0, "min_hour": 6, "stop_atr": 1.5})
    time_stop_h: int | None = 12

    def compute(self, df):
        c = df["close"]
        vwap, sd = ind.anchored_vwap_daily(df)
        z = (c - vwap) / sd.where(sd > 0)
        hour_ok = df.index.hour >= self.p("min_hour")
        delta = ind.order_flow_delta(df)
        a = ind.atr(df, 14)
        k = self.p("stop_atr")
        return pd.DataFrame({
            "long_entry": hour_ok & (z < -self.p("z")) & (delta > delta.shift()),
            "short_entry": hour_ok & (z > self.p("z")) & (delta < delta.shift()),
            "stop_long": c - k * a, "stop_short": c + k * a,
            "tp_long": vwap, "tp_short": vwap,
            "exit_long": df.index.hour == 23, "exit_short": df.index.hour == 23, "atr": a,
        }, index=df.index)
