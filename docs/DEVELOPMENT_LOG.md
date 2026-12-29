# 專案開發進度與功能摘要

本文件摘要目前行情儀表板已完成的功能。資料存在 CSV，GitHub Pages 顯示儀表板，GitHub Actions 排程抓價，LINE 推播摘要與警示。

線上儀表板：[https://ericsutw.github.io/basic/](https://ericsutw.github.io/basic/)

## 觀察名單

抓什麼、板上顯示什麼、LINE 講什麼，都以 `data/watchlist.json` 為準。

目前啟用 18 檔：BTC、USD/TWD、USD/VND、TWD/VND、USD/CNY、CNY/TWD、台銀黃金、台積電 2330、聯電 2303、創意 3443、志強-KY 6768、寶成 9904、豐泰 9910、鈺齊-KY 9802、NVIDIA NVDA、AMD、adidas ADS.DE、國際金價 GC=F。上述標的都進入 LINE 每日摘要。清祿鞋業未上市櫃，沒有可用代碼，因此未加入。

`data/alerts.json` 只保留額外規則，例如 USD/TWD 跌破 31.0 的到價通知。異常波動的標的與門檻讀觀察名單。

本機 `control_center.py` 的行情選單也讀這份 JSON。

## 核心功能

- **行情抓取**：`python scripts/fetch_quotes.py` 依觀察名單更新 CSV，並寫入 `data/latest.json`。抓價不需要 LINE 密鑰。
- **匯率與股票**：Yahoo Finance／yfinance；台股收盤後可改讀 TWSE。TWD/VND 由 USD/TWD 與 USD/VND 計算。
- **台銀黃金**：寫入 `data/gold_prices.csv`。儀表板與 LINE 使用 `buy_price`（本行買入價）；`sell_price` 仍保存。抓盤後／當日最後一筆掛牌。
- **儀表板**：`index.html` 讀觀察名單、最新快照與 CSV。分類頁籤為全部／台股／國際股票／匯率／黃金／加密貨幣，卡片標示新鮮度，可切換 1W／1M／3M／6M／1Y／ALL。

## 自動化與雲端

- **Daily Update**：每 30 分鐘（以及每天 04:50 UTC）執行 `fetch_quotes.py`，把 CSV 與 `data/latest.json` 寫回 `main`。本身不呼叫 LINE。
- **LINE notify**：`main` 上的 `data/latest.json` 更新後發送 LINE。Secrets 只使用變數名稱 `LINE_CHANNEL_ACCESS_TOKEN` 與 `LINE_USER_ID`。
- **健康檢查**：每天 00:20 UTC 檢查快照與啟用標的是否過期或缺資料。
- **GitHub Pages**：來源是 `main` 根目錄。

每日摘要一天三次，對準 09:00、11:50、16:00 ICT。

## 檔案結構

- `data/watchlist.json`：觀察名單
- `data/currency/*.csv`、`data/gold_prices.csv`：行情 CSV
- `data/latest.json`：最新快照
- `index.html`：網頁儀表板
- `scripts/`：抓價、快照、LINE、健康檢查
- `.github/workflows/`：Actions 排程
- `control_center.py`：本機操作選單
