#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-line summary of assets/data/market-data.json for a commit message."""

import json
from pathlib import Path

data = json.loads(
    (Path(__file__).resolve().parent.parent / "assets" / "data" / "market-data.json").read_text(encoding="utf-8")
)
tickers = data.get("tickers", {})
sample = list(tickers.items())[:4]
parts = ", ".join(f"{sym} ${t['price']:.2f} {t['yieldPct']:.2f}%" for sym, t in sample)
print(f"as of {data.get('asOf')}, USDKRW {data.get('usdkrw')}, {len(tickers)} tickers ({parts})")
