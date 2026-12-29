# Python Control Center

Welcome to your personal Python automation workspace! This project is a collection of scripts and tools designed to help you control your computer and automate daily tasks.

## 行情追蹤

觀察標的寫在 `data/watchlist.json`（id、顯示名稱、分類、來源、交易時段、警示門檻、啟用旗標）。新增或移除標的只需改這份 JSON。台銀黃金仍是特殊來源，儀表板、LINE 摘要與黃金異常波動一律使用 **本行買入價**。儀表板依分類顯示全部／台股／匯率／黃金／加密貨幣，並以綠／黃／紅標示資料新鮮度。

抓價不需要 LINE 密鑰。在專案根目錄執行：

```bash
pip install -r requirements.txt
python scripts/fetch_quotes.py
```

這會更新 `data/` 底下的 CSV，並寫入 `data/latest.json`。若台銀回傳瀏覽器驗證頁，腳本會改用本機 Chrome／Chromium（可設 `CHROME_PATH`）。找不到資料表格、回傳空值、或黃金最新日期超過 10 天時，程式以非零狀態結束，不會假裝更新完成。

`.github/workflows/daily_update.yml` 每 30 分鐘抓價並推送 CSV 與 `data/latest.json`，本身不呼叫 LINE。`data/latest.json` 進入 `main` 後，`.github/workflows/notify.yml` 才發送 LINE。沒有 LINE secrets 時，抓價仍可獨立完成。

## Structure

- `scripts/`: Contains individual automation scripts.
- `lib/`: Shared libraries and utilities.
- `requirements.txt`: Python dependencies.

## Tools

### System Monitor (`system_monitor.py`)

即時系統監控面板，支援多種視圖切換：
- **5 種視圖模式**：CPU、記憶體、磁碟 I/O、網路 I/O、程式存活時間
- **互動式切換**：使用鍵盤快捷鍵 (1-5 或 C/M/D/N/U) 即時切換視圖
- **即時更新**：自動更新系統資源使用情況
- **美觀介面**：使用 rich 庫建立彩色終端介面

```bash
# 執行系統監控
python scripts\system_monitor.py

# 自訂參數（顯示 Top 15，每 0.5 秒更新）
python scripts\system_monitor.py -n 15 -r 0.5
```

## Getting Started

1.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

2.  **Run a Script**:
    Navigate to the `scripts` directory and run the desired script:
    ```bash
    python scripts/your_script_name.py
    ```
