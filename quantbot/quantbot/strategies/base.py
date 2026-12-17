"""Interface commune des stratégies (module de détection des configurations).

Une stratégie travaille sur SON timeframe (ex. 4h) et renvoie un DataFrame indexé sur
l'heure d'OUVERTURE des bougies de ce timeframe. Une ligne n'est exploitable qu'à la
CLÔTURE de la bougie : le moteur décale automatiquement d'une durée de bougie.

Colonnes produites :
  long_entry / short_entry : bool   intention d'entrée à la clôture
  stop_long  / stop_short  : float  stop initial absolu
  tp_long    / tp_short    : float  objectif absolu (NaN = aucun)
  limit_long / limit_short : float  prix d'ordre limite (NaN = ordre au marché)
  exit_long  / exit_short  : bool   sortie discrétionnaire à la clôture
  atr                      : float  ATR (unités de prix) pour le trailing
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quantbot.features.indicators import resample_ohlc

COLUMNS = ["long_entry", "short_entry", "stop_long", "stop_short", "tp_long", "tp_short",
           "limit_long", "limit_short", "exit_long", "exit_short", "atr"]


@dataclass
class Strategy:
    name: str = "base"
    timeframe: str = "4h"
    params: dict = field(default_factory=dict)
    # gestion de position (en multiples d'ATR / de R / en bougies 1h)
    trail_atr: float | None = None     # trailing stop chandelier
    be_r: float | None = None          # break-even quand +be_r R atteint
    time_stop_h: int | None = None     # sortie forcée après N heures
    limit_expiry_h: int = 0            # durée de vie d'un ordre limite
    allow_short: bool = True

    def p(self, key, default=None):
        return self.params.get(key, default)

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:  # df = bougies du timeframe
        raise NotImplementedError

    def signals(self, df1h: pd.DataFrame) -> pd.DataFrame:
        df = df1h if self.timeframe == "1h" else resample_ohlc(df1h, self.timeframe)
        out = self.compute(df)
        for c in COLUMNS:
            if c not in out:
                out[c] = False if c.endswith(("entry", "exit_long", "exit_short")) else np.nan
        if not self.allow_short:
            out["short_entry"] = False
        out[["long_entry", "short_entry", "exit_long", "exit_short"]] = (
            out[["long_entry", "short_entry", "exit_long", "exit_short"]].fillna(False).astype(bool))
        return out[COLUMNS]
