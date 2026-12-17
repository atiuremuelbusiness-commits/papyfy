"""Gestionnaire du risque (portefeuille).

Toutes les règles ne peuvent que RÉDUIRE ou BLOQUER le risque ; aucune ne l'augmente
après une perte (pas de martingale, pas de grid, pas de "recovery").
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RiskState:
    peak_equity: float
    day: object = None
    day_start_equity: float = 0.0
    day_blocked: bool = False
    killed: bool = False
    kill_reason: str = ""
    events: list = field(default_factory=list)


class RiskManager:
    def __init__(self, cfg: dict, initial_equity: float):
        self.cfg = cfg
        self.state = RiskState(peak_equity=initial_equity, day_start_equity=initial_equity)
        self.manual_stop = False          # arrêt humain (kill switch manuel)

    # -- suivi -----------------------------------------------------------------
    def on_bar(self, ts, equity: float) -> None:
        st = self.state
        day = ts.normalize()
        if day != st.day:
            st.day, st.day_start_equity, st.day_blocked = day, equity, False
        st.peak_equity = max(st.peak_equity, equity)
        if equity <= st.day_start_equity * (1 - self.cfg["daily_loss_limit"]) and not st.day_blocked:
            st.day_blocked = True
            st.events.append((ts, "daily_loss_limit", equity))
        dd = 1 - equity / st.peak_equity
        if dd >= self.cfg["max_drawdown_kill"] and not st.killed:
            st.killed, st.kill_reason = True, f"max drawdown {dd:.1%}"
            st.events.append((ts, "kill_switch_drawdown", equity))

    def drawdown(self, equity: float) -> float:
        return 1 - equity / self.state.peak_equity

    # -- décisions -------------------------------------------------------------
    def can_open(self, n_open: int, n_same_dir: int, gross_lev: float) -> tuple[bool, str]:
        c, st = self.cfg, self.state
        if self.manual_stop:
            return False, "manual_stop"
        if st.killed:
            return False, "killed"
        if st.day_blocked:
            return False, "daily_loss_limit"
        if n_open >= c["max_positions"]:
            return False, "max_positions"
        if n_same_dir >= c["max_same_direction"]:
            return False, "max_same_direction"
        if gross_lev >= c["max_gross_leverage"]:
            return False, "max_gross_leverage"
        return True, ""

    def risk_fraction(self, equity: float, macro_mult: float) -> float:
        r = self.cfg["risk_per_trade"] * macro_mult
        dd = self.drawdown(equity)
        for thr, mult in sorted(self.cfg.get("dd_throttle", []), reverse=True):
            if dd >= thr:
                r *= mult
                break
        return r

    def size(self, equity: float, entry: float, stop: float, risk_frac: float,
             gross_notional: float) -> float:
        dist = abs(entry - stop)
        if dist <= 0 or risk_frac <= 0:
            return 0.0
        qty = equity * risk_frac / dist
        max_notional = min(self.cfg["max_position_leverage"] * equity,
                           self.cfg["max_gross_leverage"] * equity - gross_notional)
        return max(0.0, min(qty, max_notional / entry))
