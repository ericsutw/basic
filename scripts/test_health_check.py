#!/usr/bin/env python3
"""Offline checks for live freshness in health_check.py."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from health_check import collect_errors

WATCHLIST = {
    "taiwan_holidays": [],
    "us_holidays": [],
    "symbols": [
        {
            "id": "BTC",
            "enabled": True,
            "timezone": "UTC",
            "market_hours": {"always_open": True},
            "fresh_hours": 2,
            "stale_hours": 6,
        }
    ],
}


def payload(generated_at: datetime, quote_ts: datetime, snapshot_status: str = "green") -> dict:
    return {
        "generated_at": generated_at.isoformat(),
        "watchlist": ["BTC"],
        "quotes": {
            "BTC": {
                "price": 1.0,
                "quote_timestamp": quote_ts.isoformat(),
                "stale": snapshot_status == "red",
                "freshness": {"status": snapshot_status, "label": "更新正常"},
            }
        },
    }


def main() -> int:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    fresh = collect_errors(
        payload(now - timedelta(minutes=20), now - timedelta(hours=1)),
        WATCHLIST,
        now=now,
    )
    if fresh:
        print("FAIL: 新鮮報價不應失敗", fresh)
        return 1

    frozen_green = collect_errors(
        payload(
            now - timedelta(hours=1),
            now - timedelta(hours=7),
            snapshot_status="green",
        ),
        WATCHLIST,
        now=now,
    )
    if not any("BTC" in line for line in frozen_green):
        print("FAIL: 快照仍標綠、但報價已超過 stale_hours 時應失敗", frozen_green)
        return 1

    stale_snapshot = collect_errors(
        payload(now - timedelta(hours=7), now - timedelta(hours=1)),
        WATCHLIST,
        now=now,
    )
    if not any("latest.json 已過期" in line for line in stale_snapshot):
        print("FAIL: generated_at 超過 6 小時應失敗", stale_snapshot)
        return 1

    mismatched = payload(now - timedelta(minutes=10), now - timedelta(hours=1))
    mismatched["watchlist"] = ["BTC", "USDTWD"]
    mismatch_errors = collect_errors(mismatched, WATCHLIST, now=now)
    if not any("觀察名單" in line for line in mismatch_errors):
        print("FAIL: 快照觀察名單不一致應失敗", mismatch_errors)
        return 1

    print("OK: health_check live freshness tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
