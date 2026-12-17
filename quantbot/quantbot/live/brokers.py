"""Brokers : PaperBroker (simulation persistante) et MT5Broker (MetaTrader 5).

Une « poche » (sleeve) = stratégie × symbole. Chaque poche a au plus une position.
Le broker ne décide de rien : il exécute l'état cible calculé par le moteur.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


class PaperBroker:
    name = "paper"

    def __init__(self, state_file: Path, initial_equity: float):
        self.file = state_file
        if state_file.exists():
            self.s = json.loads(state_file.read_text())
        else:
            self.s = {"cash": initial_equity, "positions": {}}

    def save(self):
        self.file.write_text(json.dumps(self.s, indent=2))

    def equity(self, prices: dict) -> float:
        eq = self.s["cash"]
        for p in self.s["positions"].values():
            eq += p["side"] * (prices[p["symbol"]] - p["entry"]) * p["qty"]
        return eq

    def positions(self) -> dict:
        return self.s["positions"]

    def open(self, sleeve, symbol, side, qty, price, sl, tp, fee_rate):
        self.s["cash"] -= price * qty * fee_rate
        self.s["positions"][sleeve] = {"symbol": symbol, "side": side, "qty": qty, "entry": price,
                                       "sl": sl, "tp": tp}

    def close(self, sleeve, price, fee_rate):
        p = self.s["positions"].pop(sleeve)
        self.s["cash"] += p["side"] * (price - p["entry"]) * p["qty"] - price * p["qty"] * fee_rate
        return p

    def modify(self, sleeve, sl, tp):
        self.s["positions"][sleeve].update(sl=sl, tp=tp)

    def spread_ok(self, symbol, max_rel_spread) -> bool:
        return True


class MT5Broker:
    """Adaptateur MetaTrader 5 (paquet Python officiel `MetaTrader5`, Windows).

    - Identifiants lus dans les variables d'environnement MT5_LOGIN / MT5_PASSWORD /
      MT5_SERVER (jamais dans le code ni la config).
    - Chaque position porte le magic number du robot et le nom de la poche en commentaire.
    - `dry_run=True` (défaut) : aucun ordre n'est envoyé, tout est journalisé.
    - Correspondance des symboles via config live.symbol_map (ex. BTCUSDT -> BTCUSD).
    """
    name = "mt5"
    MAGIC = 26121701

    def __init__(self, symbol_map: dict, dry_run: bool = True):
        import MetaTrader5 as mt5  # noqa: N813  (Windows uniquement)
        self.mt5, self.map, self.dry = mt5, symbol_map, dry_run
        if not mt5.initialize(login=int(os.environ["MT5_LOGIN"]), password=os.environ["MT5_PASSWORD"],
                              server=os.environ["MT5_SERVER"]):
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        info = mt5.account_info()
        if info is None:
            raise RuntimeError("MT5 : compte inaccessible")
        self.is_demo = info.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO

    def equity(self, prices=None) -> float:
        return float(self.mt5.account_info().equity)

    def positions(self) -> dict:
        out = {}
        for p in self.mt5.positions_get() or []:
            if p.magic == self.MAGIC:
                out[p.comment] = {"symbol": p.symbol, "side": 1 if p.type == 0 else -1,
                                  "qty": p.volume, "entry": p.price_open, "sl": p.sl, "tp": p.tp,
                                  "ticket": p.ticket}
        return out

    def _lots(self, sym, qty):
        si = self.mt5.symbol_info(sym)
        lots = qty / si.trade_contract_size
        step = si.volume_step
        lots = max(si.volume_min, min(si.volume_max, round(lots / step) * step))
        return lots

    def spread_ok(self, symbol, max_rel_spread) -> bool:
        t = self.mt5.symbol_info_tick(self.map.get(symbol, symbol))
        return t is not None and t.bid > 0 and (t.ask - t.bid) / t.bid <= max_rel_spread

    def _send(self, req):
        if self.dry:
            return {"dry_run": True, **req}
        r = self.mt5.order_send(req)
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"order_send: {getattr(r, 'retcode', None)} {self.mt5.last_error()}")
        return r._asdict()

    def open(self, sleeve, symbol, side, qty, price, sl, tp, fee_rate=None, max_deviation_points=50):
        sym = self.map.get(symbol, symbol)
        t = self.mt5.symbol_info_tick(sym)
        req = {"action": self.mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": self._lots(sym, qty),
               "type": self.mt5.ORDER_TYPE_BUY if side > 0 else self.mt5.ORDER_TYPE_SELL,
               "price": t.ask if side > 0 else t.bid, "sl": float(sl),
               "tp": float(tp) if tp == tp and tp else 0.0,
               "deviation": max_deviation_points,      # protection contre le slippage
               "magic": self.MAGIC, "comment": sleeve[:31],
               "type_filling": self.mt5.ORDER_FILLING_IOC}
        return self._send(req)

    def close(self, sleeve, price=None, fee_rate=None):
        p = self.positions()[sleeve]
        t = self.mt5.symbol_info_tick(p["symbol"])
        req = {"action": self.mt5.TRADE_ACTION_DEAL, "symbol": p["symbol"], "volume": p["qty"],
               "type": self.mt5.ORDER_TYPE_SELL if p["side"] > 0 else self.mt5.ORDER_TYPE_BUY,
               "position": p["ticket"], "price": t.bid if p["side"] > 0 else t.ask,
               "deviation": 50, "magic": self.MAGIC, "comment": "close " + sleeve[:24],
               "type_filling": self.mt5.ORDER_FILLING_IOC}
        return self._send(req)

    def modify(self, sleeve, sl, tp):
        p = self.positions()[sleeve]
        req = {"action": self.mt5.TRADE_ACTION_SLTP, "position": p["ticket"], "symbol": p["symbol"],
               "sl": float(sl), "tp": float(tp) if tp == tp and tp else 0.0}
        return self._send(req)

    def save(self):
        pass
