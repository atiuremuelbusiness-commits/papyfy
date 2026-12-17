# Rapport d'étude quantitative — QuantBot

*Rédigé le 2026-12-17. Toutes les valeurs ci-dessous proviennent de tests réellement exécutés
(scripts et fichiers sources indiqués). Simulation uniquement.*

## Verdict

**Le système V1 n'est pas validé.** Il est positif hors échantillon (+22,6 % sur 2023-01 → 2026-11,
Sharpe 0,47, max DD 13,8 %), mais :

- l'avantage disparaît à coûts ×3 (Sharpe 0,00) et devient mince à coûts ×2 (0,23) ;
- après correction du nombre d'essais (375 au moment du calcul, 519 à la fin de l'étude),
  le **Deflated Sharpe ≈ 0,0001** (seuil requis 0,90) ;
- le bootstrap par blocs donne **24 % de probabilité d'un Sharpe réel ≤ 0** ;
- **sans les 5 meilleurs trades sur 850, le holdout est négatif** (−8,4 k$ sur 100 k$) ;
- des variations de ±25 % de certains paramètres ramènent le Sharpe du holdout à ≈ 0 ;
- en walk-forward 2023-2026 (procédure de production), V1 fait un Sharpe de 0,30 (PF 1,04),
  sous le critère de 0,5.
- Sur la même période, **détenir du BTC a fait +259 % (Sharpe 0,94)**, avec un drawdown
  de 53 % contre 14 % pour le robot.

Ce qui tient le mieux, partout (IS, walk-forward, holdout) : la **cassure de Donchian 4h** filtrée
par la tendance longue. Le candidat V2 (Donchian + TSMOM, ré-optimisation semestrielle) a été
identifié sur des données déjà vues : il doit être jugé en **paper trading prospectif** (voir
`IMPROVEMENT_PLAN.md`).

## 1. Choix du marché et des données

| Option | Données accessibles et vérifiables | Coûts | Décision |
|---|---|---|---|
| Crypto (BTC, ETH, BNB, XRP, LTC, ADA) perpétuels USDT | Oui : archives officielles Binance 1h depuis 2017, volume acheteur agressif, **funding réel** | 5 bp taker | **Retenu** |
| Forex / indices via MT5 | Pas de source intraday historique fiable accessible depuis l'environnement de recherche ; données de courtier hétérogènes | spread variable | Supporté par l'adaptateur MT5, pas étudié |
| Actions US | Uniquement mensuel (S&P) accessible | — | Écarté |

Le choix est d'abord dicté par la **qualité des données disponibles** : un robot testé sur des données
douteuses ne vaut rien. Le funding moyen observé (≈ 0,011 % / 8 h, soit ~12 %/an payé par les
positions acheteuses) est intégré au backtest. Univers figé a priori (6 actifs listés avant 2018 ;
biais de survie résiduel reconnu).

Contrôle qualité : 43 bougies décalées de 28 minutes (maintenance Binance de février 2018)
ré-alignées ; environ 100 heures manquantes (pannes de l'exchange) traitées comme « pas de cotation ».

## 2. Étude comparative (in-sample 2018-2022, paramètres a priori, coûts ×2)

Source : `results/phase1_comparison.csv` (`scripts/study_compare.py`).

| Stratégie | TF | Sharpe | Rendement | Max DD | PF | Trades | Années + | Actifs + | Critères |
|---|---|---|---|---|---|---|---|---|---|
| Donchian trend | 4h | 1,23 | +107 % | 10,4 % | 2,44 | 236 | 5/5 | 5/6 | ✔ |
| TSMOM | 1D | 1,29 | +64 % | 5,7 % | 1,75 | 434 | 5/5 | 6/6 | ✔ |
| Squeeze breakout | 4h | 1,28 | +199 % | 21,0 % | 1,44 | 833 | 4/5 | 6/6 | ✔ |
| SMC BOS + FVG | 4h | −1,02 | −20 % | 21,3 % | 0,66 | 405 | 0/5 | 1/6 | ✖ |
| RSI(2) mean reversion | 1h | −0,93 | −18 % | 23,1 % | 0,72 | 762 | 0/5 | 1/6 | ✖ |
| Bollinger range | 1h | −1,24 | −22 % | 22,3 % | 0,47 | 222 | 0/5 | 0/6 | ✖ |
| VWAP + order flow | 1h | −1,00 | −18 % | 25,2 % | 0,67 | 376 | 0/5 | 0/6 | ✖ |

**Smart Money Concepts — diagnostic (3 variantes, coûts ×2)** :

| Variante | Sharpe | PF |
|---|---|---|
| FVG, objectif 1,5R | −1,31 | 0,64 |
| FVG, swings de 5 bougies | −0,34 | 0,87 |
| BOS, entrée au marché + trailing | 0,84 | 1,42 |

Le retour du prix dans le FVG après un BOS est plus souvent le signe d'un échec de la cassure que
d'un « rechargement institutionnel ». La seule composante SMC utile est la cassure de structure,
c'est-à-dire du suivi de tendance, déjà couvert (et mieux) par Donchian.

**Non testés, faute de données** : order flow réel (carnet d'ordres, tick data) et volume profile
fin. Seul un proxy (delta acheteur/vendeur agressif des bougies) a été utilisé, dans la stratégie VWAP.

**Machine learning** : non retenu. Avec environ 200 à 800 trades par stratégie en IS, un filtre
ML (meta-labeling) aurait plus de paramètres libres que d'information exploitable. L'échec du
holdout vient de la faiblesse de l'avantage, pas d'un manque de filtrage. Voir le plan d'amélioration.

## 3. Module macroéconomique

Séries point-in-time, décalées de leur délai de publication : VIX (J+1), DXY reconstruit à partir
des taux de change H.10 de la Fed (J+8), rendement 10 ans US (M+1), CPI (+45 j). Classification
en 4 régimes (haussier, baissier, neutre, forte incertitude) à seuils fixés a priori
(`quantbot/macro/regime.py`). Calendrier FOMC (dates programmées) + NFP.

Résultats en walk-forward in-sample (2020-2022) :

| Composant | Effet sur le Sharpe | Effet sur le max DD | Décision |
|---|---|---|---|
| Biais directionnel macro | baisse dans 4 variantes sur 5 | baisse | **rejeté** |
| Blackout ±2 h FOMC/NFP | légèrement négatif | ≈ | **rejeté** (option configurable) |
| Suspension en forte incertitude (VIX ≥ 30 ou +35 % en 5 j) | ≈ (1,02 vs 1,04) | 22,3 % → 16,8 % | **gardé** comme protection du capital |

Conclusion honnête : la macro, telle que modélisée, **ne crée pas de rendement** sur les cryptos à
horizon de quelques jours. Elle sert uniquement à réduire l'exposition en période de stress.

## 4. Système V1 (figé le 2022-12-31) et paramètres

| Brique | Règles | Paramètres figés |
|---|---|---|
| Donchian trend 4h | Clôture au-dessus du plus haut des N bougies et au-dessus de l'EMA 1200 (≈ 200 jours). Stop initial k×ATR14, trailing chandelier k×ATR, sortie sur canal N/2 opposé | N = 120 (20 j), k = 5 |
| TSMOM 1D | Signe du rendement sur L jours, confirmé par le rendement sur 7 jours. Stop et trailing k×ATR20 | L = 28, k = 3 |
| Squeeze 4h | Largeur de Bollinger dans son 20e centile, puis cassure du canal à 20 bougies. Stop 2,5 ATR, break-even à +1R | pct = 0,2, trailing = 4,5 |
| Risque | 0,5 %/trade, ≤ 6 positions, ≤ 4 dans le même sens, levier ≤ 1,5×/position et 3× au total, −3 %/jour → plus d'entrée ce jour-là, DD −25 % → arrêt d'urgence, risque ×0,5 au-delà de 10 % de DD et ×0,25 au-delà de 15 % | `config/default.yaml` |

Paramètres sélectionnés par la procédure « plateau » (Sharpe moyen d'un point et de ses voisins
sur une grille 3×3, coûts ×2), jamais à la main.

## 5. Résultats de validation

### Walk-forward (24 mois d'apprentissage / 6 mois de test, coûts ×1)

| Variante | 2020-2022 Sharpe | 2020-2022 DD | 2023-2026 Sharpe | 2023-2026 PF | 2023-2026 DD |
|---|---|---|---|---|---|
| V1 ens3 + macro | 1,08 | 14,5 % | 0,30 | 1,04 | 16,7 % |
| Donchian | 1,00 | 14,0 % | 0,62 | 1,30 | 8,4 % |
| TSMOM | 0,65 | 8,1 % | 0,33 | 0,94 | 7,8 % |
| Squeeze | 1,19 | 26,0 % | −0,14 | 0,94 | 24,7 % |
| ens2 (Donchian + TSMOM) | 1,01 | 11,7 % | 0,78 | 1,19 | 6,4 % |

Les paramètres choisis changent d'un segment à l'autre (TSMOM : L = 14, 56, 14…), ce qui montre
qu'il n'y a pas d'optimum stable.

### Holdout 2023-01 → 2026-11 (V1 figé, une seule exécution)

| Scénario | Rendement | CAGR | Sharpe | Max DD | PF | Trades |
|---|---|---|---|---|---|---|
| Coûts de base | +22,6 % | 5,3 % | 0,47 | 13,8 % | 1,15 | 850 |
| Spread variable | +26,1 % | 6,1 % | 0,53 | 13,6 % | 1,17 | 841 |
| Coûts ×2 | +8,4 % | 2,1 % | 0,23 | 13,9 % | 1,05 | 847 |
| Spread variable ×2 | +1,2 % | 0,3 % | 0,08 | 14,4 % | 1,01 | 839 |
| Coûts ×3 | −0,9 % | −0,2 % | 0,00 | 17,2 % | 0,99 | 848 |

Autres mesures sur les coûts de base : taux de réussite 33 %, espérance +0,10R par trade, Sortino 0,78,
plus long drawdown 546 jours. P&L par brique : Donchian +11,8 k$ (PF 1,85), Squeeze +16,7 k$ (PF 1,17),
TSMOM −6,5 k$ (PF 0,79). Achats +28,3 k$, ventes −6,4 k$.

### Monte-Carlo (10 000 rééchantillonnages des 850 trades du holdout)

Rendement p5 / p50 / p95 : −10 % / +22 % / +72 %. Probabilité de perte : 14,7 %.
Max DD p50 / p95 / p99 : 12,8 % / 23,3 % / 28,6 %.

### Régimes (walk-forward 2020-2022 + holdout, rendements annualisés)

Marché haussier BTC : +13,9 % (Sharpe 0,91). Range : +10,4 % (0,84). Marché baissier : +4,6 % (0,37).
Faible volatilité : Sharpe 0,97. Forte volatilité : 0,33.

### Périodes de pertes (holdout)

Le pire drawdown (−13,8 %, de 2023-01 à 2023-10, récupéré en 2024-04) est dû surtout à Squeeze et
aux ventes à découvert (61 % des pertes). Le deuxième (−11,6 %, de 2024-04 à 2025-07) a duré 546 jours.
Détail : `results/robustness.json`.

## 6. Critères du protocole (V1)

| Critère | Résultat | Statut |
|---|---|---|
| Walk-forward : Sharpe ≥ 0,5 et PF ≥ 1,1 | 0,30 / 1,04 (2023-26) | ✖ |
| Holdout : rendement > 0, PF ≥ 1,1, DD ≤ 30 % | +22,6 % / 1,15 / 13,8 % | ✔ |
| Monte-Carlo : DD p95 ≤ 35 %, P(perte) < 20 % | 23,3 % / 14,7 % | ✔ |
| Deflated Sharpe ≥ 0,90 | ≈ 0,0001 | ✖ |
| Plateau ±25 % | effondrements sur le holdout | ✖ |

## 7. Erreurs de méthode reconnues

1. La perte des ventes à découvert était visible dans le walk-forward in-sample et n'a pas été
   exploitée avant le holdout.
2. Squeeze a été retenu pour son Sharpe in-sample élevé, alors que sa sensibilité au trailing et
   aux coûts avait été relevée : c'est la brique qui s'est effondrée.
3. Un bug de cache (long-only) a été détecté parce que les résultats étaient identiques au long/short.
   Il a été corrigé et un test de non-régression a été ajouté ; il n'affectait que l'itération 2.
