# 行情儀表板

個人行情追蹤：資料存在 CSV，GitHub Pages 顯示儀表板，GitHub Actions 排程抓價，LINE 推播摘要與警示。

線上儀表板：[https://ericsutw.github.io/basic/](https://ericsutw.github.io/basic/)

## 觀察名單

抓什麼、板上顯示什麼、LINE 講什麼，都以 `data/watchlist.json` 為準。新增或移除標的只需改這份 JSON（id、顯示名稱、分類、來源、交易時段、警示門檻、是否進入每日摘要、啟用旗標）。

目前啟用 18 檔：BTC、USD/TWD、USD/VND、TWD/VND、USD/CNY、CNY/TWD、台銀黃金、台積電 2330、聯電 2303、創意 3443、志強-KY 6768、寶成 9904、豐泰 9910、鈺齊-KY 9802、NVIDIA NVDA、AMD、adidas ADS.DE、國際金價 GC=F。上述標的都進入 LINE 每日摘要。清祿鞋業未上市櫃，沒有可用代碼，因此未加入。

`data/alerts.json` 只保留額外規則，例如 USD/TWD 跌破 31.0 的到價通知。異常波動的標的與門檻讀觀察名單。

## 資料與黃金買賣價

- 匯率、股票、國際金價寫入 `data/currency/*.csv`。
- 台銀黃金寫入 `data/gold_prices.csv`，欄位為 `date,buy_price,sell_price,timestamp`。
- `buy_price` 是台灣銀行黃金存摺 **本行買入價**（銀行向客戶買回）。`sell_price` 是 **本行賣出價**（客戶向銀行買進）。
- 儀表板、LINE 每日摘要與黃金異常波動一律使用 **本行買入價**。賣出價仍寫進 CSV，不拿來顯示或通知。
- 黃金抓的是盤後／當日最後一筆掛牌（`/gold/csv/{YYYY-MM}/TWD/1`）。最新牌價超過 10 天時，抓價以失敗結束。
- 每次成功抓價會寫入 `data/latest.json`，供儀表板漲跌、新鮮度與 LINE 使用。

## 本機抓價

抓價不需要 LINE 密鑰。在專案根目錄執行：

```bash
pip install -r requirements.txt
python scripts/fetch_quotes.py
```

這會更新 CSV 與 `data/latest.json`。若台銀回傳瀏覽器驗證頁，腳本會改用本機 Chrome／Chromium（可設 `CHROME_PATH`）。找不到資料、回傳空值、或報價過期時，程式以非零狀態結束。

只檢查、不發送 LINE：

```bash
python scripts/line_messaging.py --from-latest data/latest.json --test
```

## GitHub Pages 儀表板

`index.html` 讀 `data/watchlist.json`、`data/latest.json` 與各標的 CSV。分類頁籤為全部／台股／國際股票／匯率／黃金／加密貨幣，卡片以綠／黃／紅標示資料新鮮度。點卡片可看 1W／1M／3M／6M／1Y／ALL 趨勢圖。

Pages 來源是 `main` 根目錄。

## GitHub Actions

| Workflow | 何時跑 | 做什麼 |
|---|---|---|
| `.github/workflows/daily_update.yml` | 每 30 分鐘，以及每天 04:50 UTC（對準 11:50 ICT）；也可手動觸發 | 執行 `fetch_quotes.py`，把 CSV 與 `data/latest.json` 寫回 `main`。本身不呼叫 LINE。 |
| `.github/workflows/notify.yml` | `main` 上的 `data/latest.json` 更新後；也可手動觸發 | 讀最新快照發送 LINE，並寫回 `data/alert_state.json`。 |
| `.github/workflows/health_check.yml` | 每 2 小時（每小時 20 分 UTC）；也可手動觸發 | 依現在時間重算新鮮度，檢查 `latest.json` 與啟用標的是否過期、缺資料，或觀察名單不一致。 |

Actions 需要 **Read and write** 權限，才能把資料 commit 回儲存庫。

## LINE secrets

在 GitHub repository secrets 設定這兩個變數名稱，不要把值寫進程式、README 或 log：

- `LINE_CHANNEL_ACCESS_TOKEN`
- `LINE_USER_ID`

沒有這兩個 secrets 時，抓價仍可獨立完成；`notify.yml` 會失敗。

每日摘要一天三次，對準 09:00、11:50、16:00 ICT。異常波動與到價通知會去重，同一時間戳不重發。
