"""Smart Money Concepts : BOS dans le sens de la structure + retour dans le FVG.

Règles (structure 4h, filtre de biais journalier) :
1. Biais : clôture > EMA(1200) en 4h (≈ EMA 200 jours) pour les achats (inverse ventes).
2. BOS haussier (pas un CHoCH) : clôture au-dessus du dernier swing high confirmé.
3. Zone d'entrée : le FVG haussier le plus récent formé pendant la jambe d'impulsion
   (entre le swing low d'origine et la bougie de BOS). Sans FVG -> 50 % de la jambe
   (« equilibrium »).
4. Ordre limite au sommet du FVG, valide `limit_expiry_h` heures.
5. Stop sous le plus bas protégé (origine de l'impulsion) - 0,25 ATR.
6. Objectif = entrée + tp_r × risque (cible de liquidité simplifiée), BE à +1R.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quantbot.features import indicators as ind
from quantbot.features.structure import fair_value_gaps, market_structure
from quantbot.strategies.base import Strategy


@dataclass
class SMCBreakRetest(Strategy):
    name: str = "smc_bos_fvg"
    timeframe: str = "4h"
    params: dict = field(default_factory=lambda: {"swing_n": 3, "ema": 1200, "tp_r": 2.5,
                                                  "max_risk_atr": 6.0})
    be_r: float | None = 1.0
    limit_expiry_h: int = 48

    def compute(self, df):
        ms = market_structure(df, self.p("swing_n"))
        fvg = fair_value_gaps(df)
        e = ind.ema(df["close"], self.p("ema"))
        a = ind.atr(df, 14)
        c, h, l = df["close"].values, df["high"].values, df["low"].values
        N = len(df)
        out = {k: np.full(N, np.nan) for k in
               ("limit_long", "limit_short", "stop_long", "stop_short", "tp_long", "tp_short")}
        le, se = np.zeros(N, bool), np.zeros(N, bool)
        tpr, mra = self.p("tp_r"), self.p("max_risk_atr")
        for t in np.flatnonzero(ms["bos"].values != 0):
            start = int(ms["leg_start"].iat[t])
            at = a.iat[t]
            if start < 0 or np.isnan(at) or np.isnan(e.iat[t]):
                continue
            if ms["bos"].iat[t] > 0 and c[t] > e.iat[t]:
                tops = fvg["fvg_bull_top"].values[start:t + 1]
                ok = ~np.isnan(tops)
                entry = tops[ok][-1] if ok.any() else (h[start:t + 1].max() + l[start:t + 1].min()) / 2
                stop = ms["protected"].iat[t] - 0.25 * at
                risk = entry - stop
                if 0 < risk <= mra * at and entry < c[t]:
                    le[t] = True
                    out["limit_long"][t], out["stop_long"][t] = entry, stop
                    out["tp_long"][t] = entry + tpr * risk
            elif ms["bos"].iat[t] < 0 and c[t] < e.iat[t]:
                bots = fvg["fvg_bear_bot"].values[start:t + 1]
                ok = ~np.isnan(bots)
                entry = bots[ok][-1] if ok.any() else (h[start:t + 1].max() + l[start:t + 1].min()) / 2
                stop = ms["protected"].iat[t] + 0.25 * at
                risk = stop - entry
                if 0 < risk <= mra * at and entry > c[t]:
                    se[t] = True
                    out["limit_short"][t], out["stop_short"][t] = entry, stop
                    out["tp_short"][t] = entry - tpr * risk
        res = pd.DataFrame(out, index=df.index)
        res["long_entry"], res["short_entry"] = le, se
        # CHoCH contre la position -> sortie (changement de caractère)
        res["exit_long"] = ms["choch"].values < 0
        res["exit_short"] = ms["choch"].values > 0
        res["atr"] = a
        return res
