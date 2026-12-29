# GitHub 部署與維運

這個儲存庫是個人行情追蹤系統：資料存在 CSV，GitHub Pages 顯示儀表板，GitHub Actions 排程抓價，LINE 推播摘要與警示。觀察名單以 `data/watchlist.json` 為準。

線上儀表板：[https://ericsutw.github.io/basic/](https://ericsutw.github.io/basic/)

更完整的本機抓價與黃金買賣價說明見根目錄 [README.md](README.md)。

## 觀察名單

抓什麼、板上顯示什麼、LINE 講什麼，都讀 `data/watchlist.json`。新增或移除標的只需改這份 JSON。

目前啟用 18 檔：BTC、USD/TWD、USD/VND、TWD/VND、USD/CNY、CNY/TWD、台銀黃金、台積電 2330、聯電 2303、創意 3443、志強-KY 6768、寶成 9904、豐泰 9910、鈺齊-KY 9802、NVIDIA NVDA、AMD、adidas ADS.DE、國際金價 GC=F。上述標的都進入 LINE 每日摘要。清祿鞋業未上市櫃，沒有可用代碼，因此未加入。

`data/alerts.json` 只保留額外規則，例如 USD/TWD 跌破 31.0 的到價通知。異常波動的標的與門檻讀觀察名單。

本機 `control_center.py` 的行情選單也讀同一份觀察名單。

## 資料檔

- 匯率、股票、國際金價：`data/currency/*.csv`
- 台銀黃金：`data/gold_prices.csv`（`date,buy_price,sell_price,timestamp`）
- 最新快照：`data/latest.json`（儀表板漲跌、新鮮度與 LINE 使用）
- 觀察名單：`data/watchlist.json`

儀表板、LINE 每日摘要與黃金異常波動使用 CSV 的 `buy_price`（本行買入價）。`sell_price` 仍寫進 CSV。黃金抓盤後／當日最後一筆掛牌（`/gold/csv/{YYYY-MM}/TWD/1`）。

## GitHub Actions

| Workflow | 何時跑 | 做什麼 |
|---|---|---|
| `.github/workflows/daily_update.yml` | 每 30 分鐘，以及每天 04:50 UTC（對準 11:50 ICT）；也可手動觸發 | 執行 `python scripts/fetch_quotes.py`，把 CSV 與 `data/latest.json` 寫回 `main`。本身不呼叫 LINE。 |
| `.github/workflows/notify.yml` | `main` 上的 `data/latest.json` 更新後；也可手動觸發 | 讀最新快照發送 LINE，並寫回 `data/alert_state.json`。 |
| `.github/workflows/health_check.yml` | 每天 00:20 UTC（台北 08:20）；也可手動觸發 | 檢查 `latest.json` 與啟用標的是否過期或缺資料。 |

上傳或維運時，請至 GitHub 專案頁面：

1. 點擊 **Settings** > **Actions** > **General**。
2. 在 **Workflow permissions** 勾選 **Read and write permissions**。
3. 點擊 **Save**。腳本需要把更新後的 CSV 與快照寫回儲存庫。

## LINE secrets

在 GitHub repository secrets 設定這兩個變數名稱，不要把值寫進程式、README 或 log：

- `LINE_CHANNEL_ACCESS_TOKEN`
- `LINE_USER_ID`

沒有這兩個 secrets 時，抓價仍可獨立完成；`notify.yml` 會失敗。

每日摘要一天三次，對準 09:00、11:50、16:00 ICT。異常波動與到價通知會去重，同一時間戳不重發。

只檢查、不發送 LINE：

```bash
python scripts/line_messaging.py --from-latest data/latest.json --test
```

## GitHub Pages 儀表板

1. 點擊 **Settings** > **Pages**。
2. 在 **Build and deployment** 下的 **Source** 選擇 **Deploy from a branch**。
3. 在 **Branch** 選擇 **main**，資料夾選擇 **/(root)**。
4. 點擊 **Save**。

`index.html` 讀 `data/watchlist.json`、`data/latest.json` 與各標的 CSV。分類頁籤為全部／台股／國際股票／匯率／黃金／加密貨幣，卡片以綠／黃／紅標示資料新鮮度。

## 專案結構

- `.github/workflows/`：抓價、LINE、健康檢查排程
- `index.html`：GitHub Pages 儀表板
- `data/`：CSV、`latest.json`、`watchlist.json`
- `scripts/`：抓價、快照、LINE、健康檢查
- `control_center.py`：本機操作選單（正式排程不走這條路徑）
