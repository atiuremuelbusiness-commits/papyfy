"""Modèle de coûts : commission, demi-spread, slippage, funding, spread variable."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantbot.config import per_symbol


@dataclass
class CostModel:
    commission_bps: float = 5.0
    maker_bps: float = 2.0
    slippage_bps: dict | float = 3.0
    half_spread_bps: dict | float = 1.0
    multiplier: float = 1.0           # stress test : coûts x2, x3
    variable_spread: bool = False     # spread proportionnel à la volatilité + bruit
    funding: bool = True
    default_funding_8h: float = 0.0001
    seed: int = 7

    @classmethod
    def from_cfg(cls, c: dict, **kw) -> "CostModel":
        base = dict(commission_bps=c["commission_bps"], maker_bps=c["maker_bps"],
                    slippage_bps=c["slippage_bps"], half_spread_bps=c["half_spread_bps"],
                    funding=c["funding"], default_funding_8h=c["default_funding_8h"])
        base.update(kw)
        return cls(**base)

    def spread_series(self, symbol: str, df: pd.DataFrame, atr_pct: pd.Series) -> np.ndarray:
        """Demi-spread (fraction) par bougie."""
        hs = per_symbol(self.half_spread_bps, symbol) * 1e-4 * self.multiplier
        if not self.variable_spread:
            return np.full(len(df), hs)
        rng = np.random.default_rng(self.seed + hash(symbol) % 1000)
        vol_ratio = (atr_pct / atr_pct.rolling(24 * 30, min_periods=24).median()).fillna(1).values
        noise = rng.lognormal(0.0, 0.5, len(df))
        return hs * np.clip(vol_ratio, 0.3, 10) * noise

    def slip(self, symbol: str) -> float:
        return per_symbol(self.slippage_bps, symbol) * 1e-4 * self.multiplier

    def fee(self, maker: bool = False) -> float:
        return (self.maker_bps if maker else self.commission_bps) * 1e-4 * self.multiplier

    def funding_series(self, funding: pd.Series, index: pd.DatetimeIndex) -> np.ndarray:
        """Taux de funding appliqué à chaque heure (0 hors des échéances 00/08/16 UTC)."""
        if not self.funding:
            return np.zeros(len(index))
        f = funding.reindex(index)
        settle = np.isin(index.hour, (0, 8, 16))
        f = f.where(~(settle & f.isna()), self.default_funding_8h)
        return np.where(settle, f.fillna(0).values, 0.0)
