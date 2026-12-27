#!/usr/bin/env python3
"""
Currency Tracker Module
匯率與加密貨幣追蹤工具
"""

import argparse
import sys
import pandas as pd
import yfinance as yf
from pathlib import Path

# Add script directory to path to import local modules
sys.path.append(str(Path(__file__).parent))

from currency_storage import CurrencyStorage
from currency_visualizer import CurrencyVisualizer
from market_utils import is_taiwan_market_open
from freshness import evaluate_freshness
from twse_mis import fetch_twse_quotes, official_close_frame
from watchlist import enabled_symbols, load_watchlist, symbol_map


def load_currency_pairs():
    pairs = {}
    fallbacks = {}
    for item in enabled_symbols():
        if item.get("source") == "bot_gold":
            continue
        ticker = "CALCULATED" if item.get("source") == "cross" else item.get("yahoo")
        pairs[item["id"]] = {"ticker": ticker, "name": item.get("name") or item["id"]}
        if item.get("history_fallback"):
            fallbacks[item["id"]] = [tuple(pair) for pair in item["history_fallback"]]
    return pairs, fallbacks


CURRENCY_PAIRS, HISTORY_FALLBACKS = load_currency_pairs()


def _flatten_download(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    frame = df.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.droplevel(1)
    return frame


def _history_span_days(storage: CurrencyStorage, code: str) -> int:
    frame = storage.load_data(code)
    if frame.empty or 'Date' not in frame.columns:
        return 0
    dates = pd.to_datetime(frame['Date'], utc=True)
    return int((dates.max() - dates.min()).days)


class CurrencyTracker:
    def __init__(self):
        self.storage = CurrencyStorage()
        self.visualizer = CurrencyVisualizer(self.storage)

    def _download(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        return _flatten_download(
            yf.download(ticker, period=period, interval=interval, progress=False)
        )

    def _ensure_history(self, code: str, ticker: str) -> bool:
        """新標的或歷史太短時補齊日線，讓儀表板 1M 以上區間有點可畫。"""
        if _history_span_days(self.storage, code) >= 60:
            return True

        print(f"  [{code}] 歷史不足 60 天，補抓較長區間...")
        daily = self._download(ticker, period='max', interval='1d')
        if not daily.empty:
            self.storage.save_data(code, daily)

        if _history_span_days(self.storage, code) >= 60:
            print(f"  [{code}] 日線歷史已補齊，約 {_history_span_days(self.storage, code)} 天")
            return True

        for period, interval in HISTORY_FALLBACKS.get(code, [('1y', '1h'), ('60d', '15m')]):
            extra = self._download(ticker, period=period, interval=interval)
            if extra.empty:
                continue
            self.storage.save_data(code, extra)
            if _history_span_days(self.storage, code) >= 60:
                print(
                    f"  [{code}] 以 {period}/{interval} 補齊歷史，"
                    f"約 {_history_span_days(self.storage, code)} 天"
                )
                return True

        print(f"  [ERROR] {code} 歷史仍不足 60 天，無法畫完整趨勢圖")
        return False

    def _apply_twse_close(self, code: str, ticker: str, quotes: dict | None = None) -> None:
        quotes = quotes if quotes is not None else fetch_twse_quotes([ticker])
        quote = quotes.get(ticker)
        daily = self._download(ticker, period="1mo", interval="1d")
        if not daily.empty:
            daily = daily.copy()
            if "Date" not in daily.columns:
                daily = daily.reset_index().rename(columns={daily.index.name or "index": "Date"})
            stamps = pd.to_datetime(daily["Date"])
            daily["Date"] = [
                pd.Timestamp(stamp).tz_localize("Asia/Taipei").replace(hour=13, minute=30).tz_convert("UTC")
                if pd.Timestamp(stamp).tzinfo is None
                else pd.Timestamp(stamp).tz_convert("Asia/Taipei").replace(hour=13, minute=30).tz_convert("UTC")
                for stamp in stamps
            ]
            self.storage.save_data(code, daily)
        if not quote:
            print(f"  [{code}] TWSE 沒有有效成交價，改用 Yahoo 日線收盤備援")
            return
        self.storage.save_data(code, official_close_frame(quote))
        print(
            f"  [{code}] TWSE 收盤 {quote['close']} "
            f"昨收 {quote['previous_close']} @ {quote['timestamp']}"
        )

    def _refresh_tw_official_closes(self) -> None:
        tw_items = [
            item for item in enabled_symbols()
            if str(item.get("yahoo") or "").endswith(".TW")
        ]
        if not tw_items:
            return
        try:
            quotes = fetch_twse_quotes([item["yahoo"] for item in tw_items])
        except Exception as exc:
            print(f"[TWSE] 官方收盤讀取失敗，改用 Yahoo 日線：{exc}")
            quotes = {}
        for item in tw_items:
            self._apply_twse_close(item["id"], item["yahoo"], quotes)

    def update(self) -> bool:
        """更新所有匯率資料。任一關鍵來源失敗時回傳 False。"""
        print("開始更新匯率資料...\n")
        failures = []

        # 1. 更新標準 Tickers
        for code, info in CURRENCY_PAIRS.items():
            ticker = info['ticker']
            if ticker == 'CALCULATED':
                continue

            file_exists = self.storage.get_file_path(code).exists()
            needs_history = _history_span_days(self.storage, code) < 60
            market_open = is_taiwan_market_open(code)
            latest = self.storage.get_latest_price(code) if file_exists else None
            item = symbol_map().get(code) or {"id": code}
            watchlist = load_watchlist()
            holidays = set(watchlist.get("taiwan_holidays") or [])
            if (item.get("market_hours") or {}).get("us_holidays"):
                holidays |= set(watchlist.get("us_holidays") or [])
            freshness = evaluate_freshness(
                item,
                None if latest is None else latest.get("Date"),
                holidays,
            )
            needs_refresh = freshness.get("status") != "green"

            # 還沒有本地檔、歷史太短、或現有報價不是綠燈時仍抓一次。
            if not market_open and file_exists and not needs_history and not needs_refresh:
                print(f"[{code}] 非交易時段，跳過更新...")
                continue

            print(f"[{code}] 正在抓取 {ticker} ({info['name']})...")
            try:
                if needs_history and not self._ensure_history(code, ticker):
                    failures.append(code)
                    continue

                # 抓取最近 7 天的 15 分鐘 K 線資料 (Intraday alerts)
                df = self._download(ticker, period="7d", interval="15m")

                if df.empty:
                    # 如果 15m 沒資料，嘗試抓取 1d (歷史備援)
                    df = self._download(ticker, period="max", interval="1d")

                if df.empty:
                    print(f"  [NO DATA] 無資料: {ticker}")
                    failures.append(code)
                    continue

                count = len(df)
                self.storage.save_data(code, df)
                if str(ticker).endswith(".TW"):
                    self._apply_twse_close(code, ticker)
                latest = self.storage.get_latest_price(code)
                if latest is None or pd.isna(latest.get('Close')):
                    print(f"  [ERROR] {code} 寫入後仍沒有有效收盤價")
                    failures.append(code)
                    continue
                print(f"  [OK] 更新完成，共 {count} 筆資料 (15m interval)")

            except Exception as e:
                print(f"  [ERROR] 更新失敗: {e}")
                failures.append(code)

        self._refresh_tw_official_closes()

        # 2. 計算交叉匯率 NTD vs VND
        if 'NTDVND' not in CURRENCY_PAIRS:
            print("\n[NTDVND] 觀察名單未啟用，略過交叉匯率")
        else:
            print(f"\n[NTDVND] 正在計算交叉匯率 NTD vs VND...")
            try:
                df_twd = self.storage.load_data('USDTWD')
                df_vnd = self.storage.load_data('USDVND')

                if df_twd.empty or df_vnd.empty:
                    print("  [ERROR] 缺少 USDTWD 或 USDVND 資料，無法計算")
                    failures.append('NTDVND')
                else:
                    # 確保 Date 是 datetime 格式並轉為 UTC 進行對齊
                    df_twd['Date'] = pd.to_datetime(df_twd['Date'], utc=True)
                    df_vnd['Date'] = pd.to_datetime(df_vnd['Date'], utc=True)

                    # 合併資料 (Inner Join by Date)
                    merged = pd.merge(df_twd[['Date', 'Close']], df_vnd[['Date', 'Close']],
                                     on='Date', how='inner', suffixes=('_TWD', '_VND'))

                    if merged.empty:
                        print("  [WARN] 合併後無重疊時間點，嘗試依日期對稱 (Asof Join)...")
                        # 如果 15m 時間點沒對上，可以用 asof join
                        df_twd = df_twd.sort_values('Date')
                        df_vnd = df_vnd.sort_values('Date')
                        merged = pd.merge_asof(df_twd[['Date', 'Close']], df_vnd[['Date', 'Close']],
                                             on='Date', suffixes=('_TWD', '_VND'))

                    if merged.empty:
                        print("  [ERROR] 交叉匯率沒有可對齊的資料")
                        failures.append('NTDVND')
                    else:
                        # 計算 1 TWD = ? VND
                        merged['Close'] = merged['Close_VND'] / merged['Close_TWD']

                        # 儲存
                        result = merged[['Date', 'Close']]
                        self.storage.save_data('NTDVND', result)
                        print(f"  [OK] 計算完成，共 {len(result)} 筆資料")

            except Exception as e:
                print(f"  [ERROR] 計算失敗: {e}")
                failures.append('NTDVND')

        if failures:
            unique = []
            for code in failures:
                if code not in unique:
                    unique.append(code)
            print("\n✗ 匯率／股票更新失敗：" + ", ".join(unique))
            return False
        return True

    def list_pairs(self):
        """列出所有幣別與最新價格"""
        print(f"\n{'代碼':<10} {'名稱':<25} {'最新價格':<15} {'日期':<12}")
        print("-" * 65)

        for code, info in CURRENCY_PAIRS.items():
            latest = self.storage.get_latest_price(code)
            if latest is not None:
                price = latest['Close']
                date = latest['Date'].strftime('%Y-%m-%d')
                print(f"{code:<10} {info['name']:<25} {price:,.4f}        {date:<12}")
            else:
                print(f"{code:<10} {info['name']:<25} {'(無資料)':<15} {'-':<12}")
        print("-" * 65)

    def show(self, pair: str, range_arg: str = '1M', save: bool = False):
        """顯示趨勢圖"""
        if pair not in CURRENCY_PAIRS:
            print(f"錯誤: 不支援的幣別代碼 '{pair}'")
            print("可用代碼: " + ", ".join(CURRENCY_PAIRS.keys()))
            return

        info = CURRENCY_PAIRS[pair]
        save_path = f"data/currency_{pair}_{range_arg}.png" if save else None

        print(f"正在顯示 {info['name']} ({range_arg}) 趨勢圖...")
        self.visualizer.plot_trend(pair, info['name'], range_arg, save_path=save_path)


def main():
    parser = argparse.ArgumentParser(description='Currency & Crypto Tracker')
    subparsers = parser.add_subparsers(dest='command', help='指令')

    # Update command
    subparsers.add_parser('update', help='更新匯率資料')

    # List command
    subparsers.add_parser('list', help='列出目前匯率')

    # Show command
    show_parser = subparsers.add_parser('show', help='顯示趨勢圖')
    show_parser.add_argument('pair', help='幣別代碼 (例如 BTC, USDTWD)')
    show_parser.add_argument('--range', default='1M', help='時間範圍 (1W, 1M, 3M, 6M, 1Y, ALL)')
    show_parser.add_argument('--save', action='store_true', help='儲存圖表圖片')

    args = parser.parse_args()
    tracker = CurrencyTracker()

    if args.command == 'update':
        sys.exit(0 if tracker.update() else 1)
    elif args.command == 'list':
        tracker.list_pairs()
    elif args.command == 'show':
        tracker.show(args.pair, args.range, args.save)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
