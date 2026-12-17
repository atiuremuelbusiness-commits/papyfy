"""Journalisation de toutes les opérations (SQLite, une ligne par événement).

Tables : decisions, orders, equity, alerts. Lisible par le tableau de bord et
exportable en CSV (`python -m quantbot.journal.logger export`)."""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from quantbot.config import ROOT

DB = ROOT / "results" / "journal.sqlite"
SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (ts TEXT, run_id TEXT, sleeve TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS orders (ts TEXT, run_id TEXT, broker TEXT, sleeve TEXT, symbol TEXT,
    side TEXT, qty REAL, price REAL, sl REAL, tp REAL, status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS equity (ts TEXT, run_id TEXT, broker_equity REAL, model_equity REAL,
    gross_exposure REAL, n_positions INTEGER);
CREATE TABLE IF NOT EXISTS alerts (ts TEXT, run_id TEXT, level TEXT, message TEXT);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Journal:
    def __init__(self, path: Path = DB, run_id: str | None = None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.executescript(SCHEMA)
        self.run_id = run_id or _now()

    def decision(self, sleeve: str, action: str, **detail):
        self._ins("decisions", (_now(), self.run_id, sleeve, action, json.dumps(detail, default=str)))

    def order(self, broker, sleeve, symbol, side, qty, price, sl, tp, status, **detail):
        self._ins("orders", (_now(), self.run_id, broker, sleeve, symbol, side, qty, price, sl, tp,
                             status, json.dumps(detail, default=str)))

    def equity(self, broker_equity, model_equity, gross, n_pos):
        self._ins("equity", (_now(), self.run_id, broker_equity, model_equity, gross, n_pos))

    def alert(self, level: str, message: str):
        self._ins("alerts", (_now(), self.run_id, level, message))
        print(f"[{level}] {message}", file=sys.stderr)

    def _ins(self, table, row):
        q = ",".join("?" * len(row))
        self.con.execute(f"INSERT INTO {table} VALUES ({q})", row)
        self.con.commit()


def export(dest: Path = ROOT / "results" / "journal_export"):
    import pandas as pd
    dest.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    for t in ("decisions", "orders", "equity", "alerts"):
        pd.read_sql(f"SELECT * FROM {t}", con).to_csv(dest / f"{t}.csv", index=False)
    print("exporté dans", dest)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "export":
    export()
