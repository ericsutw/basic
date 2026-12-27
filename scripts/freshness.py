#!/usr/bin/env python3
"""Market-aware freshness for watchlist symbols."""

from __future__ import annotations

from datetime import datetime, time, timedelta

import pandas as pd
import pytz

TAIPEI = pytz.timezone("Asia/Taipei")
SAIGON = pytz.timezone("Asia/Saigon")
UTC = pytz.UTC


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _as_utc(value) -> datetime | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize("UTC")
    return stamp.tz_convert("UTC").to_pydatetime()


def is_taiwan_holiday(day, holidays: set[str]) -> bool:
    return day.isoformat() in holidays


def is_session_day(item: dict, local_dt: datetime, holidays: set[str]) -> bool:
    hours = item.get("market_hours") or {}
    if hours.get("always_open"):
        return True
    weekday = local_dt.isoweekday()
    if hours.get("weekdays_only") and weekday >= 6:
        return False
    days = hours.get("days")
    if days and weekday not in days:
        return False
    if hours.get("taiwan_holidays") and is_taiwan_holiday(local_dt.date(), holidays):
        return False
    if hours.get("us_holidays") and local_dt.date().isoformat() in holidays:
        return False
    return True


def session_bounds(item: dict, local_dt: datetime):
    hours = item.get("market_hours") or {}
    if hours.get("always_open") or hours.get("weekdays_only") or not hours.get("start"):
        start = local_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        end = local_dt.replace(hour=23, minute=59, second=59, microsecond=0)
        return start, end
    start_t = _parse_hhmm(hours["start"])
    end_t = _parse_hhmm(hours["end"])
    start = local_dt.replace(hour=start_t.hour, minute=start_t.minute, second=0, microsecond=0)
    end = local_dt.replace(hour=end_t.hour, minute=end_t.minute, second=0, microsecond=0)
    return start, end


def last_session_close(item: dict, now: datetime, holidays: set[str]) -> datetime:
    tz = pytz.timezone(item.get("timezone") or "Asia/Taipei")
    local_now = now.astimezone(tz)
    hours = item.get("market_hours") or {}
    if hours.get("always_open"):
        return local_now

    cursor = local_now
    for _ in range(14):
        if is_session_day(item, cursor, holidays):
            start, end = session_bounds(item, cursor)
            if cursor >= start:
                return min(cursor, end) if cursor <= end else end
        cursor = (cursor - timedelta(days=1)).replace(hour=23, minute=59, second=0, microsecond=0)
    return local_now


def format_dual_time(stamp: datetime | None) -> dict:
    if stamp is None:
        return {"taipei": None, "saigon": None}
    if stamp.tzinfo is None:
        stamp = UTC.localize(stamp)
    return {
        "taipei": stamp.astimezone(TAIPEI).strftime("%Y-%m-%d %H:%M"),
        "saigon": stamp.astimezone(SAIGON).strftime("%Y-%m-%d %H:%M"),
    }


def evaluate_freshness(item: dict, quote_ts, holidays: set[str], now=None, failed: bool = False) -> dict:
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = UTC.localize(now)
    stamp = _as_utc(quote_ts)
    times = format_dual_time(stamp)
    if failed or stamp is None:
        return {
            "status": "red",
            "label": "失敗／缺資料",
            "age_hours": None,
            "updated_at": times,
        }

    expected = last_session_close(item, now, holidays)
    tz = pytz.timezone(item.get("timezone") or "Asia/Taipei")
    quote_day = stamp.astimezone(tz).date()
    expected_day = expected.astimezone(tz).date()
    age_hours = (now - stamp).total_seconds() / 3600
    lag_hours = (expected.astimezone(UTC) - stamp).total_seconds() / 3600
    fresh_hours = float(item.get("fresh_hours", 6))
    stale_hours = float(item.get("stale_hours", 72))

    hours = item.get("market_hours") or {}
    if hours.get("always_open"):
        if age_hours <= fresh_hours:
            status, label = "green", "更新正常"
        elif age_hours <= stale_hours:
            status, label = "amber", "稍舊"
        else:
            status, label = "red", "過期"
    elif quote_day >= expected_day:
        # Last trading-day data stays normal on nights, weekends, and holidays.
        status, label = "green", "更新正常"
    else:
        if lag_hours <= stale_hours or age_hours <= stale_hours:
            status, label = "amber", "稍舊"
        else:
            status, label = "red", "過期"

    return {
        "status": status,
        "label": label,
        "age_hours": round(age_hours, 2),
        "updated_at": times,
    }
