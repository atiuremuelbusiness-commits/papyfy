"""Exécution autonome (paper par défaut) — à lancer à chaque heure UTC (+1 min).

Principe de PARITÉ : à chaque exécution, le moteur de backtest (causal, testé) est
rejoué de `live.start` jusqu'à la dernière bougie clôturée. Son état final (positions,
stops, ordres en attente) est l'état CIBLE. Le runner aligne le broker sur cet état,
quantités mises à l'échelle du capital réel du broker.

Garde-fous :
  - fichier STOP à la racine du projet  -> arrêt d'urgence humain : tout est clôturé,
    plus aucune entrée (supprimer le fichier pour reprendre) ;
  - données périmées (> 2 h)            -> aucune nouvelle entrée, alerte ;
  - kill switch drawdown du moteur      -> clôture et arrêt ;
  - écart de capital broker/modèle      -> alerte ;
  - spread courant anormal              -> entrée refusée ;
  - mode `live` verrouillé              -> voir _live_authorized().
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from quantbot.backtest.runner import DATA, final_system, load_market, run_backtest
from quantbot.config import ROOT, load_config, per_symbol
from quantbot.data.binance import update_klines
from quantbot.journal.logger import Journal
from quantbot.live.brokers import MT5Broker, PaperBroker

STOP_FILE = ROOT / "STOP"
LIVE_FILE = ROOT / "config" / "LIVE_AUTHORIZED"
LIVE_PHRASE = "J'AI LU LES RISQUES ET J'AUTORISE LE TRADING REEL"


def _live_authorized(cfg) -> tuple[bool, str]:
    """Le réel exige TROIS actions humaines explicites et récentes."""
    if cfg.get("mode") != "live":
        return False, "config mode != live"
    if os.environ.get("QUANTBOT_LIVE_ACK") != LIVE_PHRASE:
        return False, "variable QUANTBOT_LIVE_ACK absente ou incorrecte"
    if not LIVE_FILE.exists():
        return False, "fichier config/LIVE_AUTHORIZED absent"
    try:
        d = pd.Timestamp(LIVE_FILE.read_text().strip().splitlines()[0])
    except Exception:
        return False, "LIVE_AUTHORIZED illisible (1re ligne = date AAAA-MM-JJ)"
    if (pd.Timestamp.now() - d).days > 30:
        return False, "autorisation de plus de 30 jours : à renouveler"
    return True, ""


def make_broker(cfg, j: Journal):
    lc = cfg.get("live", {})
    kind = lc.get("broker", "paper")
    if kind == "paper":
        return PaperBroker(ROOT / "results" / "paper_state.json", cfg["risk"]["initial_equity"])
    if kind == "mt5":
        ok, why = _live_authorized(cfg)
        b = MT5Broker(lc.get("symbol_map", {}), dry_run=not ok)
        if not ok:
            j.alert("INFO", f"MT5 en dry-run (réel non autorisé : {why})")
        if ok and not b.is_demo:
            j.alert("WARN", "MT5 : compte RÉEL — trading réel autorisé par l'utilisateur")
        return b
    raise ValueError(kind)


def run_once(source: str = "api") -> None:
    cfg = load_config()
    lc = cfg.get("live", {})
    j = Journal()
    broker = make_broker(cfg, j)
    # 1. données
    last = {}
    for s in cfg["universe"]:
        try:
            last[s] = update_klines(s, DATA, source)
        except Exception as e:  # réseau
            j.alert("WARN", f"mise à jour {s} impossible : {e}")
    load_market.cache_clear()
    data, _ = load_market(tuple(cfg["universe"]))
    prices = {s: float(d["close"].iloc[-1]) for s, d in data.items()}
    newest = min(d.index[-1] for d in data.values()) + pd.Timedelta(hours=1)
    stale = (pd.Timestamp.now(tz="UTC") - newest) > pd.Timedelta(hours=lc.get("max_data_age_h", 2))
    if stale:
        j.alert("WARN", f"données périmées (dernière clôture {newest}) : pas de nouvelle entrée")
    # 2. arrêt d'urgence humain
    if STOP_FILE.exists():
        for sleeve in list(broker.positions()):
            p = broker.positions()[sleeve]
            r = broker.close(sleeve, prices[p["symbol"]], 5e-4)
            j.order(broker.name, sleeve, p["symbol"], "close", p["qty"], prices[p["symbol"]], None, None,
                    "manual_stop", result=r)
        broker.save()
        j.alert("CRIT", "fichier STOP présent : positions clôturées, robot à l'arrêt")
        return
    # 3. état cible = moteur rejoué (même code que le backtest)
    res = run_backtest(final_system(cfg), lc.get("start", "2026-06-01"),
                       str(pd.Timestamp.now(tz="UTC").date()), cfg=cfg)
    model_eq = float(res.equity.dropna().iloc[-1])
    if res.killed:
        j.alert("CRIT", "kill switch drawdown du modèle déclenché : arrêt")
    beq = broker.equity(prices)
    scale = beq / model_eq
    j.equity(beq, model_eq, sum(abs(p["qty"]) * prices[p["symbol"]] for p in broker.positions().values()),
             len(broker.positions()))
    target = {t["sleeve"]: t for t in res.open_state if t["side"] != 0 and not t["pending_exit"]}
    held = broker.positions()
    fee = per_symbol(cfg["costs"]["commission_bps"], "x") * 1e-4
    # 4. sorties : poches détenues mais plus dans la cible
    for sleeve in list(held):
        if sleeve not in target:
            p = held[sleeve]
            r = broker.close(sleeve, prices[p["symbol"]], fee)
            j.order(broker.name, sleeve, p["symbol"], "close", p["qty"], prices[p["symbol"]], None, None,
                    "sent", result=r)
            j.decision(sleeve, "exit", reason="absent de l'état cible")
    # 5. entrées et mises à jour des stops
    max_rel_spread = lc.get("max_live_spread", 0.002)
    for sleeve, t in target.items():
        if sleeve in broker.positions():
            p = broker.positions()[sleeve]
            if abs(p["sl"] - t["stop"]) > 1e-9 * max(1, t["stop"]):
                broker.modify(sleeve, t["stop"], t["tp"])
                j.decision(sleeve, "move_stop", old=p["sl"], new=t["stop"])
            continue
        if stale or res.killed:
            j.decision(sleeve, "skip_entry", reason="stale" if stale else "killed")
            continue
        if not broker.spread_ok(t["symbol"], max_rel_spread):
            j.decision(sleeve, "skip_entry", reason="abnormal_spread")
            continue
        px = prices[t["symbol"]]
        # n'entrer que si le prix n'a pas déjà dépassé le stop du modèle
        if (t["side"] > 0 and px <= t["stop"]) or (t["side"] < 0 and px >= t["stop"]):
            j.decision(sleeve, "skip_entry", reason="price beyond stop")
            continue
        qty = t["qty"] * scale
        r = broker.open(sleeve, t["symbol"], t["side"], qty, px, t["stop"], t["tp"], fee)
        j.order(broker.name, sleeve, t["symbol"], "buy" if t["side"] > 0 else "sell", qty, px,
                t["stop"], t["tp"], "sent", result=r, model_entry=t["entry"])
        j.decision(sleeve, "entry", side=t["side"], qty=qty, stop=t["stop"])
    # 6. stops du PaperBroker (le broker MT5 les gère côté serveur)
    if isinstance(broker, PaperBroker):
        for sleeve, p in list(broker.positions().items()):
            d = data[p["symbol"]].iloc[-1]
            if (p["side"] > 0 and d["low"] <= p["sl"]) or (p["side"] < 0 and d["high"] >= p["sl"]):
                broker.close(sleeve, p["sl"], fee)
                j.order("paper", sleeve, p["symbol"], "stop", p["qty"], p["sl"], None, None, "filled")
    broker.save()
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"),
          f"modèle={model_eq:,.0f} broker={beq:,.0f} positions={len(broker.positions())}")


def main():
    ap = argparse.ArgumentParser(description="QuantBot runner (paper par défaut)")
    ap.add_argument("--loop", action="store_true", help="tourne en continu, à chaque heure")
    ap.add_argument("--source", default="api", choices=["api", "archive"])
    a = ap.parse_args()
    while True:
        try:
            run_once(a.source)
        except Exception as e:
            Journal().alert("CRIT", f"erreur d'exécution : {e!r}")
        if not a.loop:
            break
        now = time.time()
        time.sleep(3600 - now % 3600 + 60)


if __name__ == "__main__":
    main()
