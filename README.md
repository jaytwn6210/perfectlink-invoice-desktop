# 請款單產生器桌機版

Windows 桌機版使用原有請款單 HTML 邏輯，採 pywebview、PyInstaller `--onedir` 與 Velopack。Excel 只在記憶體中解析；輸出的 Excel／PDF 由使用者自行選擇儲存，程式不保留完整匯入檔或 RAW DATA。內嵌示範工作簿已從桌機版移除。

## 開發

1. 安裝 Python 3.14、.NET SDK 與 Microsoft Edge WebView2 Runtime。
2. `python -m venv .venv`
3. `.venv\Scripts\python -m pip install -r requirements.txt`
4. `.venv\Scripts\python desktop_app.py`
5. `.\build.ps1` 建立 `Releases` 中的安裝程式與更新套件。

更新採可選擇安裝。離線或檢查失敗時可繼續使用。只有透過 Velopack Setup 安裝的版本才能接收後續更新；既有 HTML 版須安裝一次桌機版。使用者資料不寫入安裝目錄。更新來源與版本在 `version.py` 設定，發佈到 GitHub 前須確認該儲存庫為公開 Releases 來源；私人儲存庫無法讓無權杖的用戶端讀取更新。

正式發佈時，以 GitHub Actions 的 tag 工作流程執行測試、建置及 `vpk upload github`。尚無舊版 Release 可做實際升級測試，首次發佈後應以隔離安裝測試後續版本。
