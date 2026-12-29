#!/usr/bin/env python3
"""Fail loudly when latest.json is stale or an enabled watchlist symbol is missing."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from freshness import evaluate_freshness
from watchlist import enabled_symbols, load_watchlist

ROOT = Path(__file__).resolve().parent.parent
LATEST = ROOT / "data" / "latest.json"
MAX_AGE = timedelta(hours=6)


def holidays_for(item: dict, watchlist: dict) -> set[str]:
    holidays = set(watchlist.get("taiwan_holidays") or [])
    hours = item.get("market_hours") or {}
    if hours.get("us_holidays"):
        holidays |= set(watchlist.get("us_holidays") or [])
    return holidays


def parse_generated_at(raw) -> datetime | None:
    try:
        generated = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    if generated.tzinfo is None:
        generated = generated.replace(tzinfo=timezone.utc)
    return generated.astimezone(timezone.utc)


def collect_errors(payload: dict, watchlist: dict, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    errors = []

    generated = parse_generated_at(payload.get("generated_at"))
    if generated is None:
        errors.append("generated_at 無法解析")
    else:
        age = now - generated
        if age > MAX_AGE:
            errors.append(f"data/latest.json 已過期（{age.total_seconds() / 3600:.1f} 小時）")

    enabled = enabled_symbols(watchlist)
    enabled_ids = [item["id"] for item in enabled]
    snapshot_ids = payload.get("watchlist")
    if snapshot_ids is not None and list(snapshot_ids) != enabled_ids:
        errors.append(
            "latest.json 觀察名單與目前啟用標的不一致："
            f"快照 {snapshot_ids}，啟用 {enabled_ids}"
        )

    quotes = payload.get("quotes") or {}
    for item in enabled:
        symbol = item["id"]
        quote = quotes.get(symbol) or {}
        if quote.get("price") is None:
            errors.append(f"{symbol} 缺少報價")
            continue
        live = evaluate_freshness(
            item,
            quote.get("quote_timestamp"),
            holidays_for(item, watchlist),
            now=now,
        )
        if live.get("status") == "red":
            age = live.get("age_hours")
            age_text = f"{age:.1f} 小時" if isinstance(age, (int, float)) else "未知時間"
            errors.append(f"{symbol} 資料過期或抓取失敗（依現在時間重算，已 {age_text}）")

    return errors


def main() -> int:
    watchlist = load_watchlist()
    enabled = enabled_symbols(watchlist)

    if not LATEST.exists():
        print("ERROR: data/latest.json 不存在")
        return 1

    try:
        payload = json.loads(LATEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: 無法讀取 data/latest.json: {exc}")
        return 1

    errors = collect_errors(payload, watchlist)
    if errors:
        print("ERROR: 健康檢查失敗")
        for line in errors:
            print(" -", line)
        return 1

    print(f"OK: latest.json 與 {len(enabled)} 個啟用標的都正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
