# Phase 1 — Étude comparative (in-sample 2018-2022, sans filtre macro)
Paramètres par défaut a priori (littérature), aucun réglage sur les données.

| strategy         | tf   |   sharpe_x1 |   sharpe_x2 | ret_x1   | ret_x2   | maxdd_x2   |   pf_x2 | win_x2   |   expR_x2 |   trades | years_pos   | assets_pos   |   costs_x2 |   funding_x2 | PASS   | failed                                              |
|:-----------------|:-----|------------:|------------:|:---------|:---------|:-----------|--------:|:---------|----------:|---------:|:------------|:-------------|-----------:|-------------:|:-------|:----------------------------------------------------|
| donchian_trend   | 4h   |        1.27 |        1.23 | 113.0%   | 107.4%   | 10.4%      |    2.44 | 44.9%    |      0.45 |      236 | 5/5         | 5/6          |      4,462 |       11,452 | True   |                                                     |
| tsmom            | 1D   |        1.38 |        1.29 | 69.2%    | 63.6%    | 5.7%       |    1.75 | 37.1%    |      0.15 |      434 | 5/5         | 6/6          |      4,280 |        6,704 | True   |                                                     |
| squeeze_breakout | 4h   |        1.6  |        1.28 | 329.9%   | 198.8%   | 21.0%      |    1.44 | 32.9%    |      0.2  |      833 | 4/5         | 6/6          |     36,854 |       26,848 | True   |                                                     |
| smc_bos_fvg      | 4h   |       -0.8  |       -1.02 | -16.8%   | -20.0%   | 21.3%      |    0.66 | 24.2%    |     -0.16 |      405 | 0/5         | 1/6          |      4,102 |          333 | False  | PF>=1.15, E>0, Sharpe>=0.6, years>=3/5, assets>=4/6 |
| rsi2_meanrev     | 1h   |       -0.62 |       -0.93 | -17.3%   | -17.9%   | 23.1%      |    0.72 | 42.8%    |     -0.1  |      762 | 0/5         | 1/6          |     15,479 |         -114 | False  | PF>=1.15, E>0, Sharpe>=0.6, years>=3/5, assets>=4/6 |
| bb_range_meanrev | 1h   |       -1.16 |       -1.24 | -21.3%   | -21.7%   | 22.3%      |    0.47 | 38.7%    |     -0.37 |      222 | 0/5         | 0/6          |      4,702 |          -43 | False  | PF>=1.15, E>0, Sharpe>=0.6, years>=3/5, assets>=4/6 |
| vwap_reversion   | 1h   |       -0.88 |       -1    | -16.3%   | -17.9%   | 25.2%      |    0.67 | 46.3%    |     -0.19 |      376 | 0/5         | 0/6          |      9,007 |            2 | False  | PF>=1.15, E>0, Sharpe>=0.6, years>=3/5, assets>=4/6 |

## donchian_trend (4h)
- params : `{'n_entry': 120, 'n_exit': 60, 'ema': 1200, 'atr_n': 14, 'stop_atr': 5.0}`
- coûts x2 — années : {2018: 0.0804, 2019: 0.1699, 2020: 0.1794, 2021: 0.3314, 2022: 0.045}
- P&L par actif : {'ADAUSDT': 8391.0, 'BNBUSDT': 35137.0, 'BTCUSDT': 35071.0, 'ETHUSDT': 24076.0, 'LTCUSDT': -2606.0, 'XRPUSDT': 7407.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 379, 'abnormal_bar': 14, 'max_positions': 4}

## tsmom (1D)
- params : `{'lookback': 28, 'fast': 7, 'atr_n': 20, 'stop_atr': 3.0}`
- coûts x2 — années : {2018: 0.0061, 2019: 0.107, 2020: 0.1717, 2021: 0.2111, 2022: 0.0352}
- P&L par actif : {'ADAUSDT': 8010.0, 'BNBUSDT': 20032.0, 'BTCUSDT': 14319.0, 'ETHUSDT': 16510.0, 'LTCUSDT': 726.0, 'XRPUSDT': 2477.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 236, 'abnormal_bar': 4, 'max_positions': 192}

## squeeze_breakout (4h)
- params : `{'bb_n': 20, 'pct_win': 180, 'pct': 0.2, 'brk_n': 20, 'atr_n': 14, 'stop_atr': 2.5}`
- coûts x2 — années : {2018: 0.7868, 2019: 0.124, 2020: 0.3336, 2021: 0.1722, 2022: -0.0482}
- P&L par actif : {'ADAUSDT': 18615.0, 'BNBUSDT': 66279.0, 'BTCUSDT': 2156.0, 'ETHUSDT': 78052.0, 'LTCUSDT': 14307.0, 'XRPUSDT': 19574.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 545, 'abnormal_bar': 15, 'max_positions': 36, 'daily_loss_limit': 5}

## smc_bos_fvg (4h)
- params : `{'swing_n': 3, 'ema': 1200, 'tp_r': 2.5, 'max_risk_atr': 6.0}`
- coûts x2 — années : {2018: -0.0276, 2019: -0.0837, 2020: -0.0464, 2021: -0.0027, 2022: -0.0559}
- P&L par actif : {'ADAUSDT': -4382.0, 'BNBUSDT': -681.0, 'BTCUSDT': -7071.0, 'ETHUSDT': -3457.0, 'LTCUSDT': -5737.0, 'XRPUSDT': 1325.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 164, 'abnormal_bar': 9, 'max_positions': 2}

## rsi2_meanrev (1h)
- params : `{'rsi_n': 2, 'lo': 5, 'hi': 95, 'trend': 800, 'exit_sma': 5, 'stop_atr': 2.5}`
- coûts x2 — années : {2018: -0.1793, 2019: 0.0, 2020: 0.0, 2021: 0.0, 2022: 0.0}
- P&L par actif : {'ADAUSDT': -714.0, 'BNBUSDT': -6873.0, 'BTCUSDT': -5898.0, 'ETHUSDT': 842.0, 'LTCUSDT': -3935.0, 'XRPUSDT': -1349.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 134, 'daily_loss_limit': 6, 'abnormal_bar': 6}

## bb_range_meanrev (1h)
- params : `{'n': 20, 'k': 2.5, 'adx_max': 20, 'stop_atr': 2.0}`
- coûts x2 — années : {2018: -0.2173, 2019: 0.0, 2020: 0.0, 2021: 0.0, 2022: 0.0}
- P&L par actif : {'ADAUSDT': -809.0, 'BNBUSDT': -4776.0, 'BTCUSDT': -5054.0, 'ETHUSDT': -6653.0, 'LTCUSDT': -2476.0, 'XRPUSDT': -1962.0}
- rejets d'entrée (risk manager) : {'abnormal_bar': 2, 'max_same_direction': 15}

## vwap_reversion (1h)
- params : `{'z': 2.0, 'min_hour': 6, 'stop_atr': 1.5}`
- coûts x2 — années : {2018: -0.179, 2019: 0.0, 2020: 0.0, 2021: 0.0, 2022: 0.0}
- P&L par actif : {'ADAUSDT': -2031.0, 'BNBUSDT': -6364.0, 'BTCUSDT': -225.0, 'ETHUSDT': -6615.0, 'LTCUSDT': -1646.0, 'XRPUSDT': -1022.0}
- rejets d'entrée (risk manager) : {'max_same_direction': 15}
