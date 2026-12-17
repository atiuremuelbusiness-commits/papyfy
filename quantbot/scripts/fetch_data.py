"""Télécharge toutes les données nécessaires (marché + macro) dans quantbot/data."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quantbot.config import load_config  # noqa: E402
from quantbot.data.binance import load_or_fetch  # noqa: E402
from quantbot.data.macro import fetch_macro  # noqa: E402


def main() -> None:
    cfg = load_config()
    data = ROOT / "data"
    fetch_macro(data)
    print("macro ok")
    for sym in cfg["universe"]:
        k, f = load_or_fetch(sym, data)
        print(f"{sym}: {len(k)} bougies {k.index[0]} -> {k.index[-1]}, funding {len(f)}")


if __name__ == "__main__":
    main()
