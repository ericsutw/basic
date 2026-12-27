#!/usr/bin/env python3
"""Official TWSE last price / previous close from the MIS quote API."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytz
import requests

TAIPEI = pytz.timezone("Asia/Taipei")
MIS_URL = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://mis.twse.com.tw/stock/index.jsp",
}


def _float(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text in {"", "-", "--"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def yahoo_to_ex_ch(ticker: str) -> str | None:
    if not ticker or not ticker.endswith(".TW"):
        return None
    return f"tse_{ticker[:-3].lower()}.tw"


def fetch_twse_quotes(tickers: list[str]) -> dict[str, dict]:
    channels = [yahoo_to_ex_ch(ticker) for ticker in tickers]
    channels = [item for item in channels if item]
    if not channels:
        return {}
    response = requests.get(
        MIS_URL,
        params={"ex_ch": "|".join(channels)},
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    quotes = {}
    for row in payload.get("msgArray") or []:
        code = str(row.get("c") or "").strip()
        last = _float(row.get("z"))
        prev = _float(row.get("y"))
        date_raw = str(row.get("d") or "")
        time_raw = str(row.get("t") or "13:30:00")
        if not code or last is None or len(date_raw) != 8:
            continue
        stamp = TAIPEI.localize(datetime.strptime(f"{date_raw} {time_raw}", "%Y%m%d %H:%M:%S"))
        quotes[f"{code}.TW"] = {
            "close": last,
            "previous_close": prev,
            "timestamp": stamp,
            "open": _float(row.get("o")),
            "high": _float(row.get("h")),
            "low": _float(row.get("l")),
        }
    return quotes


def official_close_frame(quote: dict) -> pd.DataFrame:
    stamp = quote["timestamp"]
    return pd.DataFrame([{
        "Date": stamp.astimezone(pytz.UTC),
        "Open": quote.get("open") or quote["close"],
        "High": quote.get("high") or quote["close"],
        "Low": quote.get("low") or quote["close"],
        "Close": quote["close"],
        "Volume": 0,
    }])
