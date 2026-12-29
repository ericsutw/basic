import sys
from datetime import datetime, time
from pathlib import Path

import pytz

sys.path.insert(0, str(Path(__file__).parent))

from watchlist import load_watchlist, symbol_map


def is_taiwan_market_open(symbol: str) -> bool:
    """Return whether this watchlist symbol should be fetched right now."""
    watchlist = load_watchlist()
    item = symbol_map(watchlist).get(symbol)
    if item is None:
        return True

    hours = item.get("market_hours") or {}
    tz = pytz.timezone(item.get("timezone") or "Asia/Taipei")
    now = datetime.now(tz)

    if hours.get("always_open") or hours.get("weekdays_only"):
        # FX and similar sources can still be downloaded after the cash session,
        # including weekends, so Friday's close is not left behind.
        return True

    holidays = set(watchlist.get("taiwan_holidays") or [])
    if hours.get("taiwan_holidays") and now.date().isoformat() in holidays:
        return False

    days = hours.get("days")
    if days and now.isoweekday() not in days:
        return False

    if hours.get("start") and hours.get("end"):
        start_h, start_m = [int(part) for part in hours["start"].split(":")]
        end_h, end_m = [int(part) for part in hours["end"].split(":")]
        start = time(start_h, start_m)
        # Keep the existing 5-minute buffer after the published close.
        end_minutes = end_h * 60 + end_m + 5
        end = time(end_minutes // 60, end_minutes % 60)
        return start <= now.time() <= end

    return True
