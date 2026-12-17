"""Simulations Monte-Carlo : rééchantillonnage des trades et bootstrap par blocs."""
from __future__ import annotations

import numpy as np
import pandas as pd


def trade_returns(trades: pd.DataFrame, equity: pd.Series) -> np.ndarray:
    """P&L de chaque trade en fraction du capital à l'entrée."""
    eq = equity.reindex(pd.to_datetime(trades["entry_time"], utc=True), method="ffill").values
    return trades["pnl"].values / eq


def bootstrap_trades(r: np.ndarray, n_sims: int = 10000, seed: int = 1) -> dict:
    rng = np.random.default_rng(seed)
    n = len(r)
    sims = rng.choice(r, size=(n_sims, n), replace=True)
    paths = np.cumprod(1 + sims, axis=1)
    final = paths[:, -1] - 1
    peak = np.maximum.accumulate(paths, axis=1)
    mdd = (1 - paths / peak).max(axis=1)
    # permutation (même trades, ordre différent) : distribution du drawdown seul
    perm = np.array([rng.permutation(r) for _ in range(min(n_sims, 5000))])
    pp = np.cumprod(1 + perm, axis=1)
    pmdd = (1 - pp / np.maximum.accumulate(pp, axis=1)).max(axis=1)
    q = lambda a, p: float(np.quantile(a, p))  # noqa: E731
    return {"n_trades": n, "final_p5": q(final, .05), "final_p50": q(final, .5), "final_p95": q(final, .95),
            "p_loss": float((final < 0).mean()), "mdd_p50": q(mdd, .5), "mdd_p95": q(mdd, .95),
            "mdd_p99": q(mdd, .99), "perm_mdd_p95": q(pmdd, .95)}


def block_bootstrap_sharpe(daily: pd.Series, block: int = 20, n_sims: int = 5000, seed: int = 2) -> dict:
    rng = np.random.default_rng(seed)
    x = daily.values
    n = len(x)
    nb = int(np.ceil(n / block))
    out = np.empty(n_sims)
    for k in range(n_sims):
        starts = rng.integers(0, n - block, nb)
        s = np.concatenate([x[i:i + block] for i in starts])[:n]
        out[k] = s.mean() / s.std() * np.sqrt(365) if s.std() > 0 else 0
    return {"sharpe_p5": float(np.quantile(out, .05)), "sharpe_p50": float(np.quantile(out, .5)),
            "sharpe_p95": float(np.quantile(out, .95)), "p_sharpe_le_0": float((out <= 0).mean())}
