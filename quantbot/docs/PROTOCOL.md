# Protocole de validation (pré-enregistré)

> Rédigé et commité **avant** l'exécution du premier backtest. Les critères ci-dessous
> ne doivent pas être modifiés après avoir vu les résultats. Toute modification
> ultérieure est datée et justifiée dans `docs/CHANGELOG_RESEARCH.md`.

## 1. Données
- Marché : contrats/paires crypto USDT les plus liquides, bougies 1h officielles Binance
  (archives publiques data.binance.vision), funding réel des perpétuels USDT-M.
- Univers figé a priori : BTC, ETH, BNB, XRP, LTC, ADA (toutes cotées depuis ≤ 2018).
  Biais de survie résiduel reconnu : ces 6 actifs existent encore aujourd'hui.
- Macro : VIX, DXY reconstruit (Fed H.10), 10 ans US (moyenne mensuelle), CPI-U.
  Chaque série est décalée de son délai de publication (voir `quantbot/data/macro.py`).
- Toutes les décisions sont prises à la **clôture** d'une bougie et exécutées à
  l'**ouverture de la bougie 1h suivante** (+ demi-spread + slippage).

## 2. Découpage
| Période | Dates | Usage |
|---|---|---|
| In-sample (IS) | 2018-01-01 → 2022-12-31 | comparaison des stratégies, choix des familles |
| Walk-forward | 2018 → 2026, fenêtres 24 mois train / 6 mois test, glissantes | choix des paramètres sans regard sur le futur |
| Holdout (OOS final) | 2023-01-01 → fin des données | évalué **une seule fois** sur le système final figé |

## 3. Modèle de coûts
- Base : commission taker 5 bp/côté (maker 2 bp), slippage 2 bp (BTC/ETH) / 5 bp (autres),
  demi-spread 0,5 bp / 2 bp, funding réel (1 bp / 8h supposé avant sa disponibilité).
- Stress : coûts ×2 et ×3 ; spread variable (proportionnel à la volatilité × bruit log-normal).
- SL/TP dans la même bougie : le **stop est supposé touché en premier** (hypothèse pessimiste).
- Ordres limites : remplis seulement si le prix traverse le niveau d'au moins le slippage.

## 4. Critères de sélection d'une stratégie (IS, coûts ×2)
1. ≥ 150 transactions sur l'IS (toutes paires confondues).
2. Profit Factor ≥ 1,15 et espérance > 0 après coûts ×2.
3. Sharpe annualisé (rendements quotidiens, 365 j) ≥ 0,6.
4. Résultat positif sur ≥ 3 des 5 années IS.
5. Résultat positif sur ≥ 4 des 6 actifs (robustesse transversale).

## 5. Critères de validation du système final
1. Walk-forward : Sharpe agrégé des segments test ≥ 0,5, PF ≥ 1,1.
2. Holdout : rendement net > 0, PF ≥ 1,1, Max DD ≤ 30 %.
3. Monte-Carlo (10 000 rééchantillonnages des trades) : DD au 95e centile ≤ 35 %,
   probabilité de rendement négatif sur le holdout < 20 %.
4. Deflated Sharpe Ratio (Bailey & López de Prado), corrigé du nombre total
   d'essais réalisés : DSR ≥ 0,90 pour être qualifié « statistiquement solide ».
5. Stabilité des paramètres : performance non effondrée à ±25 % des paramètres (plateau).

Un composant (filtre macro, ML, filtre de régime…) n'est conservé que s'il améliore
le résultat **hors échantillon** (walk-forward) et non seulement l'IS.

## 6. Issue
- Si tous les critères sont remplis : « candidat validé pour paper trading » (jamais
  « rentable »). Passage au réel : interdit sans validation indépendante et autorisation
  humaine explicite.
- Si des critères échouent : le rapport le dit explicitement, et la recherche continue.
