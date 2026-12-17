# QuantBot — robot de trading systématique (recherche et simulation)

> **Statut : prototype de recherche, NON VALIDÉ pour le réel.** Le système V1 est positif hors
> échantillon, mais son avantage n'est pas statistiquement significatif et il est sensible aux coûts
> (voir `docs/STUDY_REPORT.md`). Aucun résultat passé ne garantit un résultat futur.

| Document | Contenu |
|---|---|
| `docs/STUDY_REPORT.md` | Étude comparative, stratégie retenue, paramètres, résultats réels, verdict |
| `docs/PROTOCOL.md` | Protocole de backtesting pré-enregistré (commité avant le premier test) |
| `docs/ARCHITECTURE.md` | Architecture, modules, garanties testées |
| `docs/CHANGELOG_RESEARCH.md` | Journal daté de chaque décision de recherche |
| `docs/IMPROVEMENT_PLAN.md` | Paper trading prospectif, pistes de recherche, rythme opérationnel |
| `results/dashboard.html` | Tableau de bord (ouvrir dans un navigateur) |

## Installation

Python 3.11 ou plus récent (testé en 3.13).

```bash
cd quantbot
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python scripts/fetch_data.py        # environ 50 Mo : bougies 1h Binance + funding + séries macro
python -m pytest -q tests           # 12 tests d'intégrité (anti-anticipation, comptabilité...)
```

Pour MetaTrader 5 (Windows uniquement) : `pip install MetaTrader5`, avec le terminal MT5 installé
et connecté.

## Reproduire l'étude (environ 10 minutes)

```bash
python scripts/study_compare.py            # phase 1 : 7 stratégies, in-sample
python scripts/study_walkforward.py is     # phase 3 : walk-forward 2020-2022
python scripts/run_holdout.py              # phase 4 : holdout V1 figé (+ stress de coûts)
python scripts/study_walkforward.py continued
python scripts/study_robustness.py         # Monte-Carlo, DSR, régimes, drawdowns, sensibilité
python scripts/study_iteration2.py         # itération 2
python scripts/build_dashboard.py          # results/dashboard.html
```

Chaque exécution ajoute ses essais à `results/trials.csv`, qui sert au calcul du Deflated Sharpe.

## Configuration (`config/default.yaml`)

- `universe` : les actifs ; `periods` : le découpage in-sample / holdout.
- `costs` : commission, slippage, spread, funding. Ne jamais les baisser sans mesure réelle.
- `risk` : risque par trade, plafonds, limite journalière, arrêt d'urgence, réduction en drawdown,
  filtres de spread et de bougie anormale.
- `macro` : seuils d'incertitude, multiplicateurs par régime, blackout d'événements
  (`config/events.csv` : colonnes `datetime_utc,event`, à compléter avec le calendrier CPI du BLS).
- `system` : les stratégies actives et leur fichier de paramètres (V2 candidat par défaut ; V1
  reproductible via `config/frozen_params.json`).
- `live` : broker (`paper` ou `mt5`), correspondance des symboles, âge maximal des données, spread
  maximal.

## Exécution autonome (paper trading)

```bash
python -m quantbot.live.runner            # une exécution (cron : 1 * * * *)
python -m quantbot.live.runner --loop     # tourne en continu, à chaque heure + 1 min
python scripts/reoptimize.py              # tous les 6 mois
python -m quantbot.journal.logger export  # journal SQLite exporté en CSV
```

- **Arrêt d'urgence humain** : créer un fichier `STOP` à la racine de `quantbot/`. À l'exécution
  suivante, toutes les positions sont clôturées et plus aucune entrée n'est prise. Supprimer le
  fichier pour reprendre.
- **MT5** : `live.broker: mt5`, identifiants dans les variables d'environnement `MT5_LOGIN`,
  `MT5_PASSWORD` et `MT5_SERVER`. Le robot reste en **dry-run** (aucun ordre envoyé) tant que le réel
  n'a pas été autorisé.
- **Réel** : verrouillé par trois actions humaines explicites — `mode: live` dans la config, la
  variable `QUANTBOT_LIVE_ACK` contenant la phrase d'acceptation des risques, et un fichier
  `config/LIVE_AUTHORIZED` daté de moins de 30 jours. À ne faire qu'après validation indépendante.

Note : l'API temps réel de Binance (`api.binance.com`) n'était pas joignable depuis l'environnement
de développement. Le runner a été testé avec `--source archive` (archives journalières, environ un
jour de retard ; les entrées ont alors été bloquées comme prévu car les données étaient périmées).
La source `api`, utilisée par défaut, n'a pas pu être testée ici.
