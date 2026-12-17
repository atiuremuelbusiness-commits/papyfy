"""Calendrier des événements macro majeurs (blackout de trading).

- FOMC : dates de décision PROGRAMMÉES (publiées un an à l'avance -> pas de biais
  d'anticipation). Les réunions d'urgence (mars 2020) sont volontairement exclues :
  elles n'étaient pas connues à l'avance. Annonce à 14:00 heure de New York.
- NFP : 1er vendredi du mois, 08:30 heure de New York (règle BLS générale ; les rares
  exceptions — shutdown, 1er vendredi trop tôt — ne sont pas modélisées).
- CPI et autres : fichier config/events.csv (colonnes : datetime_utc,event) à
  compléter avec le calendrier officiel du BLS.

⚠ Les dates FOMC 2025-2026 sont à revérifier sur federalreserve.gov avant usage réel.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

FOMC = """
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
""".split()


def _ny(ts_local: pd.Timestamp) -> pd.Timestamp:
    return ts_local.tz_localize("America/New_York").tz_convert("UTC")


def event_times(start="2017-01-01", end="2027-12-31", extra_csv: Path | None = None) -> pd.DatetimeIndex:
    ev = [_ny(pd.Timestamp(d) + pd.Timedelta(hours=14)) for d in FOMC]
    for m in pd.date_range(start, end, freq="MS"):
        first_fri = m + pd.offsets.Week(weekday=4) if m.weekday() != 4 else m
        ev.append(_ny(first_fri + pd.Timedelta(hours=8, minutes=30)))
    if extra_csv and Path(extra_csv).exists():
        df = pd.read_csv(extra_csv)
        ev += list(pd.to_datetime(df["datetime_utc"], utc=True))
    return pd.DatetimeIndex(sorted(ev))


def blackout_mask(index: pd.DatetimeIndex, hours: float, extra_csv: Path | None = None) -> pd.Series:
    """True si l'heure tombe à moins de `hours` d'un événement."""
    ev = event_times(extra_csv=extra_csv)
    mask = pd.Series(False, index=index)
    w = pd.Timedelta(hours=hours)
    for e in ev:
        lo, hi = index.searchsorted(e - w), index.searchsorted(e + w)
        mask.iloc[lo:hi] = True
    return mask
