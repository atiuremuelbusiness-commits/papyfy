"""Classification du contexte macroéconomique (point-in-time).

Entrées (déjà décalées de leur délai de publication, cf. data/macro.py) :
  - DXY : tendance du dollar (DXY / SMA60 - 1). Dollar fort = conditions financières
    plus restrictives, historiquement défavorable aux actifs risqués et aux cryptos.
  - 10 ans US : variation sur 3 mois. Hausse rapide des taux = resserrement.
  - CPI YoY : accélération de l'inflation au-dessus de 3 % = Fed plus restrictive.
  - VIX : niveau (aversion au risque) et choc (variation 5 jours).

Score de -4 à +4, seuils fixés A PRIORI (non optimisés) :
  uncertain : VIX >= 30 ou VIX +35 % en 5 jours  (prioritaire)
  bullish   : score >= +2       bearish : score <= -2      neutral : sinon
"""
from __future__ import annotations

import numpy as np
import pandas as pd

REGIMES = ("bullish", "bearish", "neutral", "uncertain")


def classify(macro: pd.DataFrame, vix_uncertain: float = 30.0, vix_jump: float = 0.35) -> pd.DataFrame:
    m = macro.copy()
    dxy_tr = m["dxy"] / m["dxy"].rolling(60, min_periods=40).mean() - 1
    y_chg = m["us10y"] - m["us10y"].shift(91)
    cpi_acc = m["cpi_yoy"] - m["cpi_yoy"].shift(91)
    vix = m["vix"]
    vix_chg = vix / vix.shift(5) - 1

    score = pd.Series(0.0, index=m.index)
    score += np.where(dxy_tr < -0.01, 1, np.where(dxy_tr > 0.01, -1, 0))
    score += np.where(y_chg < -0.25, 1, np.where(y_chg > 0.50, -1, 0))
    score += np.where((cpi_acc > 0) & (m["cpi_yoy"] > 3), -1, np.where(cpi_acc < 0, 1, 0))
    score += np.where(vix < 16, 1, np.where(vix > 24, -1, 0))

    regime = np.where(score >= 2, "bullish", np.where(score <= -2, "bearish", "neutral"))
    unc = (vix >= vix_uncertain) | (vix_chg >= vix_jump)
    regime = np.where(unc, "uncertain", regime)
    return pd.DataFrame({"score": score, "regime": regime, "dxy_trend": dxy_tr,
                         "y10_chg_3m": y_chg, "cpi_acc_3m": cpi_acc, "vix": vix,
                         "vix_chg_5d": vix_chg}, index=m.index)


def regime_hourly(reg: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """Régime connu à chaque heure (valeur du jour, connue dès 00:00 UTC car les
    séries sont déjà décalées d'au moins un jour)."""
    r = reg["regime"].reindex(reg.index.union(index)).ffill().reindex(index)
    return r.fillna("neutral")
