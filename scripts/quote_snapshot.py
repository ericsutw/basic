#!/usr/bin/env python3
"""Build data/latest.json from the CSVs on disk. Does not talk to LINE."""

import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytz

sys.path.insert(0, str(Path(__file__).parent))

from currency_storage import CurrencyStorage
from freshness import evaluate_freshness
from gold_price_storage import GoldPriceStorage
from watchlist import enabled_symbols, load_watchlist, quote_meta, required_ids, summary_ids

ROOT = Path(__file__).resolve().parent.parent
TAIPEI = pytz.timezone("Asia/Taipei")
UTC = pytz.UTC


def _watchlist():
    return load_watchlist()


def _holidays(watchlist=None, item=None):
    data = watchlist or _watchlist()
    holidays = set(data.get("taiwan_holidays") or [])
    hours = (item or {}).get("market_hours") or {}
    if hours.get("us_holidays"):
        holidays |= set(data.get("us_holidays") or [])
    if item is None:
        holidays |= set(data.get("us_holidays") or [])
    return holidays


def _number(value):
    if value is None or pd.isna(value):
        return None
    return float(value)


def _change_percent(price, previous):
    if price is None or previous in (None, 0):
        return None
    return round((price - previous) / previous * 100, 6)


def _aware(value, assume_tz):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize(assume_tz)
    return stamp


def is_stale(symbol, quote_ts, now=None, item=None, holidays=None):
    """True when the stored quote is too old to treat as a current price."""
    watchlist = _watchlist()
    item = item or next((row for row in enabled_symbols(watchlist) if row["id"] == symbol), None)
    holidays = holidays if holidays is not None else _holidays(watchlist, item)
    result = evaluate_freshness(item or {"id": symbol}, quote_ts, holidays, now=now)
    return result["status"] == "red"


def previous_day_close(df, current_date):
    """Previous Taipei calendar day's close. Same rule the LINE summary already uses."""
    if df.empty or len(df) <= 1:
        return None
    frame = df.copy()
    frame["Date"] = pd.to_datetime(frame["Date"])
    if frame["Date"].dt.tz is None:
        frame["Date"] = frame["Date"].dt.tz_localize("UTC").dt.tz_convert(TAIPEI)
    else:
        frame["Date"] = frame["Date"].dt.tz_convert(TAIPEI)

    current = pd.to_datetime(current_date)
    if current.tzinfo is None:
        current = current.tz_localize("UTC").tz_convert(TAIPEI)
    else:
        current = current.tz_convert(TAIPEI)

    earlier = frame[frame["Date"].dt.date < current.date()]
    if earlier.empty:
        return _number(frame.iloc[-2]["Close"])
    return _number(earlier.iloc[-1]["Close"])


def format_change(price, previous):
    if not previous:
        return ""
    pct = ((price - previous) / previous) * 100
    abs_pct = abs(pct)
    if pct > 0:
        return f"🔺 {abs_pct:.2f}%"
    if pct < 0:
        return f"🔻 {abs_pct:.2f}%"
    return f"➖ {abs_pct:.2f}%"


def format_summary(quotes, now=None):
    """Daily summary text. Gold uses the buy price and zero decimal places."""
    now = now or datetime.now(TAIPEI)
    today_val = now.strftime("%m/%d")
    lines = ["📊 每日行情摘要"]
    for symbol in summary_ids():
        quote = quotes.get(symbol)
        if not quote or quote.get("price") is None:
            continue
        price = quote["price"]
        date_str = str(quote.get("quote_timestamp") or "")[:10][-5:].replace("-", "/")
        display_date = f" ({date_str})" if date_str and date_str != today_val else ""
        decimals = 0 if symbol == "Gold" else 2
        change = format_change(price, quote.get("previous_close") or 0)
        lines.append(f"{symbol}{display_date}: {price:,.{decimals}f} {change}")
    return "\n".join(lines)


def _attach_freshness(quote, item, holidays, now, failed=False):
    freshness = evaluate_freshness(
        item,
        quote.get("quote_timestamp") if quote else None,
        holidays,
        now=now,
        failed=failed or quote is None,
    )
    if quote is None:
        return None
    quote["freshness"] = freshness
    quote["stale"] = freshness["status"] == "red"
    quote["name"] = item.get("name")
    quote["category"] = item.get("category")
    return quote


def _gold_quote(storage: GoldPriceStorage, item, holidays, now):
    frame = storage.load_data()
    if frame.empty:
        return None
    frame = frame.sort_values("date")
    latest = frame.iloc[-1]
    previous = _number(frame.iloc[-2]["buy_price"]) if len(frame) > 1 else None
    price = _number(latest["buy_price"])
    quote_ts = _aware(latest["date"], TAIPEI)
    meta = quote_meta(item)
    quote = {
        "price": price,
        "previous_close": previous,
        "change_percent": _change_percent(price, previous),
        "quote_timestamp": quote_ts.isoformat() if quote_ts is not None else None,
        "timezone": meta["timezone"],
        "source": meta["source"],
        "buy_price": price,
        "sell_price": _number(latest.get("sell_price")),
    }
    quote = _attach_freshness(quote, item, _holidays(item=item), now)
    return quote, str(latest["date"]), previous


def _currency_quote(storage: CurrencyStorage, item, holidays, now):
    symbol = item["id"]
    frame = storage.load_data(symbol)
    if frame.empty:
        return None
    latest = frame.iloc[-1]
    price = _number(latest["Close"])
    previous = previous_day_close(frame, latest["Date"])
    sequence_previous = _number(frame.iloc[-2]["Close"]) if len(frame) > 1 else None
    quote_ts = _aware(latest["Date"], "UTC")
    meta = quote_meta(item)
    quote = {
        "price": price,
        "previous_close": previous,
        "change_percent": _change_percent(price, previous),
        "quote_timestamp": quote_ts.isoformat() if quote_ts is not None else None,
        "timezone": meta["timezone"],
        "source": meta["source"],
    }
    quote = _attach_freshness(quote, item, _holidays(item=item), now)
    return quote, str(latest["Date"]), sequence_previous


def detect_alerts(gold_storage=None, currency_storage=None, alerts_file=None):
    """Abnormal-move and price-target alerts. Not de-duplicated."""
    gold_storage = gold_storage or GoldPriceStorage()
    currency_storage = currency_storage or CurrencyStorage()
    watchlist = _watchlist()
    holidays = _holidays(watchlist)
    items = {row["id"]: row for row in enabled_symbols(watchlist)}
    alerts_file = Path(alerts_file) if alerts_file else ROOT / "data" / "alerts.json"
    configs = []
    if alerts_file.exists():
        with open(alerts_file, "r", encoding="utf-8") as handle:
            configs = json.load(handle).get("alerts", [])

    # Watchlist thresholds are the source of truth for enabled symbols.
    seen = set()
    merged = []
    for alert in configs:
        merged.append(alert)
        seen.add((alert.get("symbol"), alert.get("type", "fluctuation")))
    for item in items.values():
        key = (item["id"], "fluctuation")
        if key not in seen:
            merged.append({
                "symbol": item["id"],
                "type": "fluctuation",
                "abnormality_threshold": item.get("alert_threshold_pct", 2.0),
            })

    now = datetime.now(UTC)
    gold_item = items.get("Gold")
    gold_parts = _gold_quote(gold_storage, gold_item, holidays, now) if gold_item else None
    detected = []
    for alert in merged:
        symbol = alert["symbol"]
        if symbol not in items:
            continue
        alert_type = alert.get("type", "fluctuation")
        target_price = alert.get("target_price")
        direction = alert.get("direction", "below")
        threshold = items[symbol].get("alert_threshold_pct", alert.get("abnormality_threshold", 2.0))

        if items[symbol].get("source") == "bot_gold":
            if gold_parts is None:
                continue
            _quote, state_value, sequence_previous = gold_parts
            price = _quote["price"]
            name = "黃金 (Gold)"
        else:
            parts = _currency_quote(currency_storage, items[symbol], holidays, now)
            if parts is None:
                continue
            _quote, state_value, sequence_previous = parts
            price = _quote["price"]
            name = symbol

        if not price or not sequence_previous or not state_value:
            continue

        change_pct = ((price - sequence_previous) / sequence_previous) * 100
        if abs(change_pct) >= threshold:
            trend = "🚨 異常變動"
            indicator = "📈" if change_pct > 0 else "📉"
            detected.append({
                "symbol": symbol,
                "type": "abnormal_move",
                "state_key": f"{symbol}_{alert_type}",
                "state_value": state_value,
                "message": f"{trend} {name}: {price:,.2f} {indicator} {abs(change_pct):.2f}% (相較於前次報價)",
            })

        if alert_type == "price_target" and target_price is not None:
            hit = None
            if direction == "above" and price >= target_price:
                hit = f"🎯 {name} 到價通知: {price:,.2f} (高於 {target_price})"
            elif direction == "below" and price <= target_price:
                hit = f"🎯 {name} 到價通知: {price:,.2f} (低於 {target_price})"
            if hit:
                detected.append({
                    "symbol": symbol,
                    "type": "price_target",
                    "state_key": f"{symbol}_{alert_type}",
                    "state_value": state_value,
                    "message": hit,
                })
    return detected


def build_payload(gold_storage=None, currency_storage=None):
    gold_storage = gold_storage or GoldPriceStorage()
    currency_storage = currency_storage or CurrencyStorage()
    watchlist = _watchlist()
    holidays = _holidays(watchlist)
    now = datetime.now(UTC)
    quotes = {}

    for item in enabled_symbols(watchlist):
        if item.get("source") == "bot_gold":
            parts = _gold_quote(gold_storage, item, holidays, now)
        else:
            parts = _currency_quote(currency_storage, item, holidays, now)
        if parts is not None:
            quotes[item["id"]] = parts[0]

    generated = datetime.now(TAIPEI)
    return {
        "generated_at": generated.isoformat(),
        "quotes": quotes,
        "alerts": detect_alerts(gold_storage, currency_storage),
        "watchlist": required_ids(watchlist),
    }


def write_payload(payload, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    return path


# Backwards-compatible names used by fetch_quotes.py
REQUIRED_SYMBOLS = required_ids()
SUMMARY_SYMBOLS = summary_ids()
