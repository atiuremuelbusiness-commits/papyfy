# Architecture

**Choix technique** : Python pour la recherche, le backtest et l'orchestration, plus un adaptateur
MetaTrader 5 (paquet Python officiel) pour l'exécution. Il n'y a pas d'Expert Advisor MQL5 : la
logique reste dans un seul code, testé, ce qui évite toute divergence entre backtest et exécution.
MT5 ne sert qu'à passer les ordres et à porter les stops côté serveur.

```
                ┌───────────────────────── config/default.yaml ─────────────────────────┐
 Binance (1h, funding) ─► data/binance.py ─┐                                             │
 VIX / H.10 / 10 ans / CPI ─► data/macro.py ─► macro/regime.py ─► multiplicateurs ─┐     │
 FOMC / NFP / events.csv ─► macro/calendar.py ─► blackout ─────────────────────────┤     │
                                           │                                       ▼     ▼
              features/indicators.py ◄─────┤                         execution/engine.py
              features/structure.py (SMC)  │   strategies/*.py ──►   (moteur événementiel 1h,
                                           └──► signaux causaux ──►   multi-actifs, capital partagé)
                                                                       │  risk/manager.py
                                                                       │  execution/costs.py
                                                                       ▼
          backtest/metrics · walkforward · montecarlo · trials ◄── résultats ──► report (dashboard)
                                                                       │
                                     live/runner.py (rejoue le moteur = état cible)
                                           │                ▲
                                           ▼                │ STOP / kill switch / données périmées
                                  live/brokers.py : PaperBroker | MT5Broker (dry-run par défaut)
                                           │
                                  journal/logger.py (SQLite) ──► scripts/build_dashboard.py
```

| N° | Module demandé | Fichier(s) |
|---|---|---|
| 1 | Collecte des données | `quantbot/data/binance.py`, `quantbot/data/macro.py` |
| 2 | Analyse technique | `quantbot/features/indicators.py`, `quantbot/features/structure.py` |
| 3 | Macroéconomie | `quantbot/macro/regime.py`, `quantbot/macro/calendar.py` |
| 4 | Détection des configurations | `quantbot/strategies/*.py` |
| 5 | Moteur de décision | `quantbot/execution/engine.py` (boucle de décision), `strategies/registry.py` |
| 6 | Gestion des positions | `engine.py` (stops, trailing, break-even, time stop, sorties) |
| 7 | Gestion du risque | `quantbot/risk/manager.py` |
| 8 | Exécution simulée | `engine.py`, `execution/costs.py`, `live/brokers.py: PaperBroker` |
| 9 | Journalisation | `quantbot/journal/logger.py`, `results/trials.csv` |
| 10 | Tableau de bord | `scripts/build_dashboard.py` → `results/dashboard.html` |

## Principes garantis par des tests (`tests/test_integrity.py`)

- **Pas d'anticipation** : pour chaque stratégie, modifier les données après une date t ne change
  aucun signal disponible avant t. Un swing n'est connu que n bougies après son sommet.
- **Exécution pessimiste** : le signal est pris à la clôture et exécuté à l'ouverture suivante ; si le
  stop et l'objectif sont touchés dans la même bougie, c'est le stop qui est retenu ; les gaps sont
  exécutés à l'ouverture.
- **Comptabilité** : le capital est réconcilié au centime avec la somme des P&L des trades
  (commissions et funding compris).
- **Parité backtest / exécution** : à chaque heure, le runner rejoue le moteur de backtest et aligne
  le broker sur l'état final du moteur.

## Contrôles de risque (tous réductifs, jamais d'augmentation après une perte)

Risque par trade, plafonds de levier par position et au total, nombre maximal de positions et de
positions dans le même sens, limite de perte journalière, réduction du risque en drawdown, arrêt
d'urgence à −25 %, filtre de bougie anormale (range > 4 ATR), filtre de spread anormal (> 3× la
normale), suspension en forte incertitude macro, protection contre le slippage (`deviation` MT5),
données périmées → aucune entrée, fichier `STOP` → arrêt humain immédiat.
