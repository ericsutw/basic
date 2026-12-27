#!/usr/bin/env python3
"""Fetch every tracked quote, update the CSVs, and write data/latest.json.

No LINE credentials are read. From the repository root:

    pip install -r requirements.txt
    python scripts/fetch_quotes.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from currency_tracker import CurrencyTracker
from gold_tracker import GoldTracker
from quote_snapshot import build_payload, format_summary, write_payload
from watchlist import enabled_symbols, required_ids


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    enabled = enabled_symbols()
    required = required_ids()
    gold_enabled = any(item.get("source") == "bot_gold" for item in enabled)

    print("Fetching currency, stocks, and cross rates...")
    if not CurrencyTracker().update():
        print("ERROR: 匯率或股票更新失敗，不寫入 data/latest.json。")
        return 1

    if gold_enabled:
        print("Fetching Bank of Taiwan gold (TWD buy/sell)...")
        if not GoldTracker(str(root / "data")).update():
            print("ERROR: 黃金價格更新失敗，不寫入 data/latest.json。")
            return 1
    else:
        print("Watchlist 未啟用台銀黃金，略過黃金抓取。")

    payload = build_payload()
    missing = [
        symbol
        for symbol in required
        if payload["quotes"].get(symbol, {}).get("price") is None
    ]
    if missing:
        print("ERROR: 缺少報價，不寫入 data/latest.json：" + ", ".join(missing))
        return 1

    stale = [
        symbol
        for symbol in required
        if payload["quotes"].get(symbol, {}).get("stale")
    ]
    if stale:
        print("ERROR: 報價過期，不寫入 data/latest.json：" + ", ".join(stale))
        return 1

    path = write_payload(payload, root / "data" / "latest.json")
    print(f"Wrote {path}")
    gold = payload["quotes"].get("Gold")
    if gold:
        print(
            f"Gold {str(gold['quote_timestamp'])[:10]} "
            f"本行買入 {gold['price']:,.0f} "
            f"change {gold['change_percent']}% stale={str(gold['stale']).lower()}"
        )
    print(f"Alerts detected: {len(payload['alerts'])}")
    print(format_summary(payload["quotes"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
