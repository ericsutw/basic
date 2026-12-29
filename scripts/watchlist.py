#!/usr/bin/env python3
"""Load data/watchlist.json. Adding or removing a symbol only needs a JSON edit."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST_PATH = ROOT / "data" / "watchlist.json"


def load_watchlist(path: Path | None = None) -> dict:
    watchlist_path = Path(path) if path else WATCHLIST_PATH
    with open(watchlist_path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload.get("symbols"), list):
        raise ValueError(f"{watchlist_path} 缺少 symbols 陣列")
    return payload


def enabled_symbols(watchlist: dict | None = None) -> list[dict]:
    data = watchlist or load_watchlist()
    return [item for item in data.get("symbols", []) if item.get("enabled", True)]


def symbol_map(watchlist: dict | None = None) -> dict[str, dict]:
    return {item["id"]: item for item in enabled_symbols(watchlist)}


def required_ids(watchlist: dict | None = None) -> list[str]:
    return [item["id"] for item in enabled_symbols(watchlist)]


def summary_ids(watchlist: dict | None = None) -> list[str]:
    items = enabled_symbols(watchlist)
    preferred = ["Gold", "USDTWD", "USDVND", "BTC"]
    ordered = [item for key in preferred for item in items if item["id"] == key]
    rest = [item for item in items if item.get("in_summary", True) and item["id"] not in preferred]
    return [item["id"] for item in ordered + rest]


def quote_meta(item: dict) -> dict:
    source = item.get("source")
    yahoo = item.get("yahoo")
    if source == "bot_gold":
        label = "Bank of Taiwan 黃金存摺 TWD 盤後最後一筆本行買入 (rate.bot.com.tw)"
    elif source == "cross":
        label = "Cross rate USDVND / USDTWD"
    else:
        label = f"Yahoo Finance {yahoo}"
    return {
        "timezone": item.get("timezone") or "UTC",
        "source": label,
    }
