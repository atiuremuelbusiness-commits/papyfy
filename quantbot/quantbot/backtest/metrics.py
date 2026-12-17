"""Métriques de performance. Rendements quotidiens (crypto : 365 jours/an)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

ANN = 365


def daily_returns(equity: pd.Series) -> pd.Series:
    d = equity.resample("D").last().dropna()
    return d.pct_change().dropna()


def max_drawdown(equity: pd.Series) -> tuple[float, int]:
    d = equity.resample("D").last().dropna()
    peak = d.cummax()
    dd = d / peak - 1
    under = dd < 0
    longest, cur = 0, 0
    for u in under.values:
        cur = cur + 1 if u else 0
        longest = max(longest, cur)
    return float(-dd.min()), longest


def summarize(equity: pd.Series, trades: pd.DataFrame) -> dict:
    r = daily_returns(equity)
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    total = equity.iloc[-1] / equity.iloc[0] - 1
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if equity.iloc[-1] > 0 else -1
    vol = r.std() * np.sqrt(ANN)
    sharpe = r.mean() / r.std() * np.sqrt(ANN) if r.std() > 0 else 0.0
    downside = r[r < 0].std()
    sortino = r.mean() / downside * np.sqrt(ANN) if downside and downside > 0 else 0.0
    mdd, dd_days = max_drawdown(equity)
    out = {"total_return": total, "cagr": cagr, "vol": vol, "sharpe": sharpe,
           "sortino": sortino, "max_dd": mdd, "max_dd_days": dd_days,
           "calmar": cagr / mdd if mdd > 0 else np.nan, "n_trades": len(trades)}
    if len(trades):
        p = trades["pnl"]
        wins, losses = p[p > 0], p[p <= 0]
        out.update({
            "win_rate": len(wins) / len(p),
            "profit_factor": wins.sum() / -losses.sum() if losses.sum() < 0 else np.inf,
            "expectancy": p.mean(),
            "expectancy_R": trades["R"].mean(),
            "avg_win_R": trades.loc[p > 0, "R"].mean(),
            "avg_loss_R": trades.loc[p <= 0, "R"].mean(),
            "costs_paid": trades["costs"].sum(),
            "funding_paid": trades["funding"].sum(),
            "avg_bars_h": trades["bars"].mean(),
        })
    else:
        out.update({"win_rate": np.nan, "profit_factor": np.nan, "expectancy": np.nan,
                    "expectancy_R": np.nan})
    out["skew"], out["kurt"] = float(stats.skew(r)) if len(r) > 3 else 0.0, \
        float(stats.kurtosis(r, fisher=False)) if len(r) > 3 else 3.0
    out["n_days"] = len(r)
    return out


def yearly_returns(equity: pd.Series) -> pd.Series:
    y = equity.resample("YE").last()
    first = equity.iloc[0]
    return y.pct_change().fillna(y.iloc[0] / first - 1)


def deflated_sharpe(sr_ann: float, n_days: int, skew: float, kurt: float,
                    n_trials: int, sr_trials_ann_std: float) -> float:
    """Deflated Sharpe Ratio (Bailey & López de Prado, 2014).
    Probabilité que le vrai Sharpe soit > 0 compte tenu du nombre d'essais."""
    if n_days < 30 or n_trials < 1:
        return np.nan
    sr = sr_ann / np.sqrt(ANN)
    sd = sr_trials_ann_std / np.sqrt(ANN)
    g = 0.5772156649
    if n_trials > 1:
        sr0 = sd * ((1 - g) * stats.norm.ppf(1 - 1 / n_trials)
                    + g * stats.norm.ppf(1 - 1 / (n_trials * np.e)))
    else:
        sr0 = 0.0
    denom = np.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr ** 2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * np.sqrt(n_days - 1) / denom))


def fmt(m: dict) -> str:
    keys = ["total_return", "cagr", "sharpe", "sortino", "max_dd", "profit_factor",
            "win_rate", "expectancy_R", "n_trades"]
    parts = []
    for k in keys:
        v = m.get(k, np.nan)
        if k in ("total_return", "cagr", "max_dd", "win_rate"):
            parts.append(f"{k}={v:.1%}")
        elif k == "n_trades":
            parts.append(f"{k}={int(v)}")
        else:
            parts.append(f"{k}={v:.2f}")
    return " ".join(parts)
