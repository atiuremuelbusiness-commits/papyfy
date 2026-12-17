# Journal de recherche (décisions datées)

## 2026-12-17 — Avant toute évaluation du holdout
- **Ambiguïté du protocole levée** : le §2 prévoyait un walk-forward 2018→2026 ET un
  holdout 2023+. Résolution (avant d'avoir vu un seul résultat post-2022) :
  1. walk-forward restreint à l'IS (tests 2020-01 → 2022-12, 6 segments) pour juger
     la méthode de sélection des paramètres ;
  2. holdout **figé** : paramètres choisis par la procédure sur 2021-01→2022-12,
     appliqués sans changement de 2023-01 à la fin des données, évalué une fois ;
  3. walk-forward prolongé 2023→2026 (ré-optimisation semestrielle sur le passé seul),
     qui est la procédure qui serait utilisée en production.
- Sélection des paramètres dans chaque segment : Sharpe moyen du point de grille ET
  de ses voisins (lissage « plateau »), coûts ×2. Grilles de 3×3 seulement.
- Phase 1 : SMC (BOS + retracement FVG), RSI(2), Bollinger range, VWAP reversion
  écartées (0/5 années positives en IS). 3 variantes SMC testées en diagnostic : seul
  le BOS en entrée au marché est positif (Sharpe 0,84) — c'est un breakout de tendance,
  dominé par Donchian ; non retenu séparément (redondant).
- Données : 43 bougies décalées de 28 min (maintenance Binance 02/2018) ré-alignées ;
  DXY reconstruit vérifié (≈102,6 au 2022-06-01, ≈114 au 2022-09-27).

## 2026-12-17 — Système figé (avant holdout)
- Walk-forward IS (tests 2020-2022, coûts x1) : ens3 Sharpe 1,04 / DD 22 % ; ens2 1,01 / 12 % ;
  squeeze seul 1,19 / 26 % ; donchian 1,00 / 14 % ; tsmom 0,65 / 8 %.
- Macro directionnel : rejeté (Sharpe plus bas dans 4/5 variantes). Blackout événements :
  rejeté (aucun gain). Suspension « incertitude » seule : gardée comme protection
  (ens3 : Sharpe 1,02 vs 1,04, DD 16,8 % vs 22,3 %).
- Choix : ens3 (donchian + tsmom + squeeze) pour la diversification des règles et le
  nombre de trades, risque 0,5 %/trade, 6 positions max, 4 max dans le même sens.
- Paramètres figés (sélection plateau sur 2021-01→2022-12, coûts x2) :
  donchian n=120 k=5 ; tsmom L=28 k=3 ; squeeze pct=0,2 trail=4,5.
- Fragilités relevées AVANT le holdout : tsmom = pic (L=14/56 bien pires) ; squeeze très
  sensible au trailing (trail=3 négatif).
