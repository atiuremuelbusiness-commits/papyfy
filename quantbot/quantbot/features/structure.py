"""Market structure / Smart Money Concepts, implémentés SANS biais d'anticipation.

- Swing high/low (fractal de largeur n) : un pivot en i n'est CONFIRMÉ qu'en i+n.
- BOS (Break of Structure) : clôture au-delà du dernier swing confirmé dans le sens
  de la structure courante.
- CHoCH (Change of Character) : première cassure contre la structure courante.
- FVG (Fair Value Gap) haussier en i : low[i] > high[i-2]  (baissier : high[i] < low[i-2]).
- Liquidité : les swings non cassés (equal highs/lows) servent de cibles.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def confirmed_swings(df: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    h, l = df["high"].values, df["low"].values
    N = len(df)
    sh = np.full(N, np.nan)   # valeur du dernier swing high CONFIRMÉ, connue en t
    sl = np.full(N, np.nan)
    sh_idx = np.full(N, -1)
    sl_idx = np.full(N, -1)
    last_h, last_l, last_hi, last_li = np.nan, np.nan, -1, -1
    for t in range(N):
        i = t - n                      # candidat confirmé à la clôture de t
        if i - n >= 0:
            win_h = h[i - n:i + n + 1]
            if h[i] == win_h.max() and (win_h == h[i]).sum() == 1:
                last_h, last_hi = h[i], i
            win_l = l[i - n:i + n + 1]
            if l[i] == win_l.min() and (win_l == l[i]).sum() == 1:
                last_l, last_li = l[i], i
        sh[t], sl[t], sh_idx[t], sl_idx[t] = last_h, last_l, last_hi, last_li
    return pd.DataFrame({"swing_high": sh, "swing_low": sl,
                         "swing_high_idx": sh_idx, "swing_low_idx": sl_idx}, index=df.index)


def market_structure(df: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    """Retourne trend (+1/-1/0), bos (+1/-1 à la bougie de cassure), choch (+1/-1),
    et le 'protected' swing (origine de l'impulsion) pour placer le stop."""
    sw = confirmed_swings(df, n)
    c = df["close"].values
    low, high = df["low"].values, df["high"].values
    N = len(df)
    trend = np.zeros(N)
    bos = np.zeros(N)
    choch = np.zeros(N)
    protected = np.full(N, np.nan)
    leg_start = np.full(N, -1)
    state, broken_h, broken_l = 0, np.nan, np.nan
    prot = np.nan
    for t in range(1, N):
        shv, slv = sw["swing_high"].iat[t - 1], sw["swing_low"].iat[t - 1]
        # cassure haussière d'un swing high pas encore cassé
        if not np.isnan(shv) and c[t] > shv and shv != broken_h:
            broken_h = shv
            li = int(sw["swing_low_idx"].iat[t - 1])
            start = li if li >= 0 else max(0, t - 20)
            prot = low[start:t + 1].min()
            leg_start[t] = start
            if state == -1:
                choch[t] = 1
            else:
                bos[t] = 1
            state = 1
        elif not np.isnan(slv) and c[t] < slv and slv != broken_l:
            broken_l = slv
            hi = int(sw["swing_high_idx"].iat[t - 1])
            start = hi if hi >= 0 else max(0, t - 20)
            prot = high[start:t + 1].max()
            leg_start[t] = start
            if state == 1:
                choch[t] = -1
            else:
                bos[t] = -1
            state = -1
        trend[t] = state
        protected[t] = prot
    out = sw.copy()
    out["trend"], out["bos"], out["choch"] = trend, bos, choch
    out["protected"], out["leg_start"] = protected, leg_start
    return out


def fair_value_gaps(df: pd.DataFrame) -> pd.DataFrame:
    h, l = df["high"], df["low"]
    bull = l > h.shift(2)
    bear = h < l.shift(2)
    return pd.DataFrame({
        "fvg_bull": bull, "fvg_bull_top": l.where(bull), "fvg_bull_bot": h.shift(2).where(bull),
        "fvg_bear": bear, "fvg_bear_top": l.shift(2).where(bear), "fvg_bear_bot": h.where(bear),
    }, index=df.index)
