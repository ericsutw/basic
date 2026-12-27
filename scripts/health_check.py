#!/usr/bin/env python3
"""Fail loudly when latest.json is stale or an enabled watchlist symbol is missing."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from watchlist import enabled_symbols, load_watchlist

ROOT = Path(__file__).resolve().parent.parent
LATEST = ROOT / "data" / "latest.json"
MAX_AGE = timedelta(hours=6)


def main() -> int:
    watchlist = load_watchlist()
    enabled = enabled_symbols(watchlist)
    errors = []

    if not LATEST.exists():
        print("ERROR: data/latest.json 不存在")
        return 1

    try:
        payload = json.loads(LATEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: 無法讀取 data/latest.json: {exc}")
        return 1

    generated_raw = payload.get("generated_at")
    try:
        generated = datetime.fromisoformat(generated_raw)
    except (TypeError, ValueError):
        errors.append("generated_at 無法解析")
        generated = None
    else:
        if generated.tzinfo is None:
            generated = generated.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - generated.astimezone(timezone.utc)
        if age > MAX_AGE:
            errors.append(f"data/latest.json 已過期（{age.total_seconds() / 3600:.1f} 小時）")

    quotes = payload.get("quotes") or {}
    for item in enabled:
        symbol = item["id"]
        quote = quotes.get(symbol) or {}
        if quote.get("price") is None:
            errors.append(f"{symbol} 缺少報價")
            continue
        freshness = (quote.get("freshness") or {}).get("status")
        if quote.get("stale") or freshness == "red":
            errors.append(f"{symbol} 資料過期或抓取失敗")

    if errors:
        print("ERROR: 健康檢查失敗")
        for line in errors:
            print(" -", line)
        return 1

    print(f"OK: latest.json 與 {len(enabled)} 個啟用標的都正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
