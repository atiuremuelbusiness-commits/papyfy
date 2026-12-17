"""Moteur de backtest / exécution simulée événementiel, horloge 1h, multi-actifs,
multi-stratégies, capital partagé.

Conventions (pessimistes par construction) :
- signal à la clôture d'une bougie du timeframe de la stratégie -> ordre à l'ouverture
  de la bougie 1h suivante ;
- ordre au marché : prix d'ouverture ± demi-spread ± slippage + commission taker ;
- ordre limite : rempli seulement si le prix traverse le niveau d'au moins le slippage ;
  commission maker ; si le stop est aussi touché dans la même bougie -> perte prise ;
- stop : si l'ouverture saute le stop, sortie à l'ouverture (gap) ; sinon au stop - slippage ;
- stop ET objectif touchés dans la même bougie -> le stop est retenu ;
- funding réel prélevé/crédité aux échéances 00/08/16 UTC.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quantbot.config import per_symbol
from quantbot.execution.costs import CostModel
from quantbot.features.indicators import atr as atr_fn
from quantbot.risk.manager import RiskManager
from quantbot.strategies.base import Strategy

TF_DELTA = {"1h": pd.Timedelta(hours=1), "4h": pd.Timedelta(hours=4), "1D": pd.Timedelta(days=1)}


@dataclass
class Sleeve:
    strategy: Strategy
    symbol: str
    # état
    pos: int = 0
    qty: float = 0.0
    entry: float = 0.0
    stop: float = np.nan
    tp: float = np.nan
    risk0: float = 0.0
    entry_i: int = -1
    best: float = 0.0
    entry_cost: float = 0.0
    funding_paid: float = 0.0
    regime: str = ""
    pend_mkt: dict | None = None
    pend_lim: dict | None = None
    pend_exit: str | None = None


@dataclass
class BacktestResult:
    equity: pd.Series
    trades: pd.DataFrame
    risk_events: list
    rejected: dict = field(default_factory=dict)
    open_state: list = field(default_factory=list)   # positions / ordres en cours à la fin
    killed: bool = False


def _align(sig: pd.DataFrame, tf: str, index: pd.DatetimeIndex) -> dict:
    s = sig.copy()
    s.index = s.index + TF_DELTA[tf]            # disponible à la clôture
    s = s[~s.index.duplicated()]
    ev = s.reindex(index)
    out = {c: ev[c].values for c in s.columns}
    for c in ("long_entry", "short_entry", "exit_long", "exit_short"):
        out[c] = ev[c].fillna(False).astype(bool).values
    out["atr"] = s["atr"].reindex(s.index.union(index)).ffill().reindex(index).values
    return out


class Engine:
    def __init__(self, data: dict, funding: dict, strategies: list[Strategy], risk_cfg: dict,
                 costs: CostModel, start=None, end=None, macro_mult: dict | None = None,
                 blackout: pd.Series | None = None, signal_cache: dict | None = None):
        idx = None
        for df in data.values():
            idx = df.index if idx is None else idx.union(df.index)
        if start is not None:
            idx = idx[idx >= pd.Timestamp(start, tz="UTC")]
        if end is not None:
            idx = idx[idx <= pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23)]
        self.index = idx
        self.risk_cfg = risk_cfg
        self.costs = costs
        self.equity0 = float(risk_cfg["initial_equity"])
        self.sleeves: list[Sleeve] = []
        self.arr: dict = {}
        self.sig: dict = {}
        for sym, df in data.items():
            d = df.reindex(idx)
            a = atr_fn(df, 14).reindex(idx)
            self.arr[sym] = {
                "o": d["open"].values, "h": d["high"].values, "l": d["low"].values,
                "c": d["close"].values, "atr": a.values,
                "hs": costs.spread_series(sym, d, a / d["close"]),
                "hs_base": per_symbol(costs.half_spread_bps, sym) * 1e-4 * costs.multiplier,
                "fund": costs.funding_series(funding.get(sym, pd.Series(dtype=float)), idx),
            }
            for st in strategies:
                key = (st.name, repr(st.params), st.allow_short, sym)
                if signal_cache is not None and key in signal_cache:
                    sig = signal_cache[key]
                else:
                    sig = st.signals(df)
                    if signal_cache is not None:
                        signal_cache[key] = sig
                self.sig[(st.name, sym)] = _align(sig, st.timeframe, idx)
                self.sleeves.append(Sleeve(st, sym))
        n = len(idx)
        self.mult_long = macro_mult["long"] if macro_mult else np.ones(n)
        self.mult_short = macro_mult["short"] if macro_mult else np.ones(n)
        self.regime = macro_mult["regime"] if macro_mult else np.array(["n/a"] * n)
        self.blackout = blackout.reindex(idx).fillna(False).values if blackout is not None else np.zeros(n, bool)

    # ------------------------------------------------------------------------
    def run(self) -> BacktestResult:
        idx, n = self.index, len(self.index)
        cash = self.equity0
        rm = RiskManager(self.risk_cfg, self.equity0)
        eq = np.empty(n)
        trades = []
        rejected: dict = {}
        costs = self.costs
        maxspread = self.risk_cfg["max_spread_mult"]
        maxrange = self.risk_cfg["max_bar_range_atr"]
        settle_hours = np.isin(idx.hour, (0, 8, 16))

        def close_pos(sv: Sleeve, i: int, px: float, reason: str, maker: bool = False):
            nonlocal cash
            fee = px * sv.qty * costs.fee(maker)
            pnl = sv.pos * (px - sv.entry) * sv.qty - fee
            cash += pnl
            gross = sv.pos * (px - sv.entry) * sv.qty
            trades.append({
                "strategy": sv.strategy.name, "symbol": sv.symbol,
                "side": "long" if sv.pos > 0 else "short",
                "entry_time": idx[sv.entry_i], "exit_time": idx[i],
                "entry": sv.entry, "exit": px, "qty": sv.qty,
                "pnl": pnl - sv.entry_cost - sv.funding_paid,
                "gross_pnl": gross, "costs": fee + sv.entry_cost, "funding": sv.funding_paid,
                "R": (pnl - sv.entry_cost - sv.funding_paid) / (sv.risk0 * sv.qty) if sv.risk0 > 0 else np.nan,
                "reason": reason, "regime": sv.regime,
                "bars": i - sv.entry_i,
            })
            sv.pos, sv.qty, sv.pend_exit, sv.funding_paid = 0, 0.0, None, 0.0

        def open_pos(sv: Sleeve, i: int, px: float, qty: float, stop: float, tp: float, maker: bool):
            nonlocal cash
            fee = px * qty * costs.fee(maker)
            cash -= fee
            sv.entry_cost = fee     # déjà débitée de cash ; mémorisée pour le P&L du trade
            sv.pos, sv.qty, sv.entry, sv.stop, sv.tp = sv.pend_side, qty, px, stop, tp
            sv.risk0, sv.entry_i, sv.best = abs(px - stop), i, px
            sv.regime = self.regime[i]

        for i in range(n):
            ts = idx[i]
            # ---------------- 1. ouverture : sorties, entrées, limites, stops -------
            for sv in self.sleeves:
                A = self.arr[sv.symbol]
                o, h, l = A["o"][i], A["h"][i], A["l"][i]
                if o != o:      # pas de cotation
                    continue
                hs, slip = A["hs"][i], costs.slip(sv.symbol)
                if sv.pos and sv.pend_exit:
                    close_pos(sv, i, o * (1 - sv.pos * (hs + slip)), sv.pend_exit)
                if sv.pend_mkt is not None:
                    pm, sv.pend_mkt = sv.pend_mkt, None
                    side = pm["side"]
                    px = o * (1 + side * (hs + slip))
                    if (side > 0 and px > pm["stop"]) or (side < 0 and px < pm["stop"]):
                        sv.pend_side = side
                        open_pos(sv, i, px, pm["qty"], pm["stop"], pm["tp"], False)
                if sv.pend_lim is not None and not sv.pos:
                    pl = sv.pend_lim
                    if i > pl["expiry"]:
                        sv.pend_lim = None
                    else:
                        side, lim = pl["side"], pl["price"]
                        hit = (l <= lim * (1 - slip)) if side > 0 else (h >= lim * (1 + slip))
                        if hit:
                            px = min(o, lim) if side > 0 else max(o, lim)
                            sv.pend_side = side
                            sv.pend_lim = None
                            open_pos(sv, i, px, pl["qty"], pl["stop"], pl["tp"], True)
                # gestion du stop / objectif sur la bougie
                if sv.pos:
                    if settle_hours[i] and i > sv.entry_i:
                        f = A["fund"][i] * sv.pos * sv.qty * o
                        sv.funding_paid += f
                        cash -= f
                    s, tp = sv.stop, sv.tp
                    if sv.pos > 0:
                        if o <= s and i > sv.entry_i:
                            close_pos(sv, i, o * (1 - hs - slip), "stop_gap")
                        elif l <= s:
                            close_pos(sv, i, s * (1 - hs - slip), "stop")
                        elif tp == tp and h >= tp:
                            close_pos(sv, i, tp, "target", maker=True)
                    else:
                        if o >= s and i > sv.entry_i:
                            close_pos(sv, i, o * (1 + hs + slip), "stop_gap")
                        elif h >= s:
                            close_pos(sv, i, s * (1 + hs + slip), "stop")
                        elif tp == tp and l <= tp:
                            close_pos(sv, i, tp, "target", maker=True)

            # ---------------- 2. clôture : valorisation + risque --------------------
            unreal, gross = 0.0, 0.0
            for sv in self.sleeves:
                if sv.pos:
                    c = self.arr[sv.symbol]["c"][i]
                    if c == c:
                        sv.last = c
                    c = getattr(sv, "last", sv.entry)
                    unreal += sv.pos * (c - sv.entry) * sv.qty
                    gross += c * sv.qty
            equity = cash + unreal
            eq[i] = equity
            rm.on_bar(ts, equity)
            if rm.state.killed:
                for sv in self.sleeves:
                    if sv.pos:
                        c = self.arr[sv.symbol]["c"][i]
                        close_pos(sv, i, (c if c == c else sv.entry), "kill_switch")
                    sv.pend_mkt = sv.pend_lim = None
                eq[i:] = cash
                break

            # ---------------- 3. gestion des positions + nouveaux signaux ----------
            n_open = sum(1 for s in self.sleeves if s.pos or s.pend_mkt or s.pend_lim)
            n_long = sum(1 for s in self.sleeves if (s.pos > 0) or (s.pend_mkt and s.pend_mkt["side"] > 0)
                         or (s.pend_lim and s.pend_lim["side"] > 0))
            n_short = n_open - n_long
            for sv in self.sleeves:
                A, S, st = self.arr[sv.symbol], self.sig[(sv.strategy.name, sv.symbol)], sv.strategy
                c = A["c"][i]
                if c != c:
                    continue
                if sv.pos:
                    a = S["atr"][i]
                    if sv.pos > 0:
                        sv.best = max(sv.best, c)
                        if st.trail_atr and a == a:
                            sv.stop = max(sv.stop, sv.best - st.trail_atr * a)
                        if st.be_r and (A["h"][i] - sv.entry) >= st.be_r * sv.risk0:
                            sv.stop = max(sv.stop, sv.entry * (1 + 2 * costs.fee()))
                        if S["exit_long"][i] or S["short_entry"][i]:
                            sv.pend_exit = "signal_exit"
                    else:
                        sv.best = min(sv.best, c)
                        if st.trail_atr and a == a:
                            sv.stop = min(sv.stop, sv.best + st.trail_atr * a)
                        if st.be_r and (sv.entry - A["l"][i]) >= st.be_r * sv.risk0:
                            sv.stop = min(sv.stop, sv.entry * (1 - 2 * costs.fee()))
                        if S["exit_short"][i] or S["long_entry"][i]:
                            sv.pend_exit = "signal_exit"
                    if st.time_stop_h and i - sv.entry_i >= st.time_stop_h:
                        sv.pend_exit = sv.pend_exit or "time_stop"
                    continue
                if sv.pend_mkt or sv.pend_lim:
                    continue
                side = 1 if S["long_entry"][i] else (-1 if S["short_entry"][i] else 0)
                if side == 0:
                    continue
                # filtres de conditions anormales
                reason = None
                if self.blackout[i]:
                    reason = "event_blackout"
                elif A["atr"][i] == A["atr"][i] and (A["h"][i] - A["l"][i]) > maxrange * A["atr"][i]:
                    reason = "abnormal_bar"
                elif A["hs"][i] > maxspread * A["hs_base"]:
                    reason = "abnormal_spread"
                mult = self.mult_long[i] if side > 0 else self.mult_short[i]
                if reason is None and mult <= 0:
                    reason = "macro_uncertain"
                if reason is None:
                    ok, why = rm.can_open(n_open, n_long if side > 0 else n_short,
                                          gross / max(equity, 1e-9))
                    if not ok:
                        reason = why
                if reason:
                    rejected[reason] = rejected.get(reason, 0) + 1
                    continue
                stop = S["stop_long"][i] if side > 0 else S["stop_short"][i]
                tp = S["tp_long"][i] if side > 0 else S["tp_short"][i]
                lim = S["limit_long"][i] if side > 0 else S["limit_short"][i]
                ref = lim if lim == lim else c
                if stop != stop or (side > 0 and stop >= ref) or (side < 0 and stop <= ref):
                    continue
                rf = rm.risk_fraction(equity, mult)
                qty = rm.size(equity, ref, stop, rf, gross)
                if qty <= 0:
                    continue
                order = {"side": side, "qty": qty, "stop": stop, "tp": tp}
                if lim == lim:
                    order.update(price=lim, expiry=i + max(1, st.limit_expiry_h))
                    sv.pend_lim = order
                else:
                    sv.pend_mkt = order
                n_open += 1
                gross += qty * ref
                if side > 0:
                    n_long += 1
                else:
                    n_short += 1

        equity = pd.Series(eq, index=idx, name="equity")
        tr = pd.DataFrame(trades)
        state = []
        for sv in self.sleeves:
            pend = sv.pend_mkt or sv.pend_lim
            if sv.pos or pend or sv.pend_exit:
                state.append({
                    "sleeve": f"{sv.strategy.name}:{sv.symbol}", "strategy": sv.strategy.name,
                    "symbol": sv.symbol, "side": sv.pos, "qty": sv.qty, "entry": sv.entry,
                    "stop": sv.stop, "tp": sv.tp, "entry_time": str(idx[sv.entry_i]) if sv.pos else None,
                    "pending_exit": sv.pend_exit,
                    "pending_entry": ({k: (float(v) if isinstance(v, (int, float, np.floating)) else v)
                                       for k, v in pend.items()} if pend else None),
                })
        return BacktestResult(equity, tr, rm.state.events, rejected, state, rm.state.killed)
