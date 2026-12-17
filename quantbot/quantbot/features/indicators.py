"""Indicateurs techniques vectorisés (aucune donnée future : chaque valeur au temps t
n'utilise que les bougies <= t)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last",
           "volume": "sum", "quote_volume": "sum", "taker_buy_base": "sum"}
    agg = {k: v for k, v in agg.items() if k in df.columns}
    out = df.resample(rule, label="left", closed="left").agg(agg)
    return out.dropna(subset=["open"])


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    pc = df["close"].shift()
    return pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(),
                      (df["low"] - pc).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    up = df["high"].diff()
    dn = -df["low"].diff()
    plus = np.where((up > dn) & (up > 0), up, 0.0)
    minus = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = atr(df, n)
    pdi = 100 * pd.Series(plus, df.index).ewm(alpha=1 / n, adjust=False).mean() / tr
    mdi = 100 * pd.Series(minus, df.index).ewm(alpha=1 / n, adjust=False).mean() / tr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0):
    m = sma(s, n)
    sd = s.rolling(n, min_periods=n).std()
    return m, m + k * sd, m - k * sd


def donchian(df: pd.DataFrame, n: int):
    """Canal des n bougies PRÉCÉDENTES (exclut la bougie courante)."""
    return df["high"].rolling(n).max().shift(), df["low"].rolling(n).min().shift()


def anchored_vwap_daily(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """VWAP ancré à 00:00 UTC + écart-type pondéré par le volume."""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    day = df.index.floor("D")
    v = df["volume"]
    cv = v.groupby(day).cumsum()
    vwap = (tp * v).groupby(day).cumsum() / cv
    var = ((tp ** 2) * v).groupby(day).cumsum() / cv - vwap ** 2
    return vwap, np.sqrt(var.clip(lower=0))


def order_flow_delta(df: pd.DataFrame) -> pd.Series:
    """Proxy d'order flow : volume acheteur agressif - volume vendeur agressif
    (champ taker_buy_base des klines Binance), normalisé par le volume."""
    buy = df["taker_buy_base"]
    return (2 * buy - df["volume"]) / df["volume"].replace(0, np.nan)
