# Plan d'amélioration continue

## Étape 1 — Paper trading prospectif du candidat V2 (obligatoire, 6 à 12 mois)

Le candidat V2 (Donchian + TSMOM, long/short, ré-optimisation semestrielle, suspension en forte
incertitude) a été choisi après avoir vu les données 2023-2026. **Seules des données futures peuvent
le valider.**

Critères pré-enregistrés (à juger au bout de 6 mois, puis de 12 mois, sans modification entre-temps) :

| Mesure | Seuil |
|---|---|
| Écart d'exécution paper / modèle | < 0,5 % du capital par mois (sinon : bug ou coûts sous-estimés) |
| Sharpe (12 mois) | ≥ 0,5 |
| Profit factor | ≥ 1,1 |
| Max DD | ≤ 15 % |
| Coûts réels / coûts modélisés | ≤ 1,5 |

Le robot V1 tourne en parallèle, comme référence (`system:` dans la config).

## Étape 2 — Pistes de recherche, par ordre de priorité

1. **Dimensionnement par volatilité au niveau du portefeuille.** Aujourd'hui, chaque trade risque
   0,5 % indépendamment de la corrélation (qui est forte entre cryptos : jusqu'à 4 positions dans
   le même sens). Viser une volatilité cible de portefeuille réduirait la concentration du risque.
2. **Réduire le coût de portage.** Le funding coûte environ 12 %/an aux acheteurs : tester un filtre
   « funding élevé → pas de nouvel achat ».
3. **Élargir l'univers** (20 à 30 perpétuels liquides, avec un univers point-in-time pour éviter le
   biais de survie) : plus de trades indépendants, donc des statistiques plus solides.
4. **Autres classes d'actifs** (FX, indices, or via MT5) avec des données de courtier fiables :
   tester si la cassure de Donchian se généralise. Ce serait la meilleure preuve de robustesse.
5. **Meta-labeling ML**, seulement quand plus de 2 000 trades seront disponibles, en walk-forward,
   et conservé uniquement s'il améliore le Sharpe hors échantillon après coûts.
6. **Macro** : remplacer les séries révisées par des vintages ALFRED (accès à `fred.stlouisfed.org`
   nécessaire) et tester la macro sur des horizons plus longs (hebdomadaires).

Toute nouvelle hypothèse suit le même cycle : formulée en in-sample, journalisée dans
`results/trials.csv` (le compteur d'essais du Deflated Sharpe), puis jugée uniquement sur des
données futures.

## Étape 3 — Passage en réel (conditionnel)

Seulement si l'étape 1 réussit, après **revue indépendante du code et des résultats**, et sur
**autorisation humaine explicite**. Commencer avec un capital limité, en utilisant le verrou à trois
clés de `quantbot/live/runner.py`.

## Rythme opérationnel

| Fréquence | Action |
|---|---|
| Chaque heure | `python -m quantbot.live.runner` (cron / Planificateur de tâches) |
| Chaque semaine | `python scripts/build_dashboard.py` ; revoir les alertes et les écarts paper / modèle |
| Tous les 6 mois | `python scripts/reoptimize.py` (prochaine échéance indiquée dans `config/live_params.json`) |
| Chaque trimestre | Relancer les tests de robustesse ; mettre à jour `docs/CHANGELOG_RESEARCH.md` |
