# 請款單產生器桌機版

Windows 桌機版使用原有請款單 HTML 邏輯，採 pywebview、PyInstaller `--onedir` 與 Velopack。目前版本為 **v1.0.1**，下一個更新版預定為 **v1.0.2**。Excel 只在記憶體中解析；輸出的 Excel／PDF 由使用者自行選擇儲存，程式不保留完整匯入檔或 RAW DATA。內嵌示範工作簿已從桌機版移除。

## 開發

1. 安裝 Python 3.14、.NET SDK 與 Microsoft Edge WebView2 Runtime。
2. `python -m venv .venv`
3. `.venv\Scripts\python -m pip install -r requirements.txt`
4. `.venv\Scripts\python desktop_app.py`
5. `.\build.ps1` 建立 `Releases` 中的安裝程式與更新套件。

啟動時先檢查最新版本，檢查完成且目前已是最新版才開放請款操作。發現新版時強制下載並安裝；離線、檢查失敗或下載失敗時維持鎖定，使用者只能重試或關閉。只有透過 Velopack Setup 安裝的版本才能接收後續更新；既有 HTML 版須安裝一次桌機版。使用者資料不寫入安裝目錄。更新來源與版本在 `version.py` 設定。**目前程式碼儲存庫為私人，尚無可公開讀取的 Release；啟用前不得把此強制更新安裝包交付終端使用者，否則程式會停在版本檢查畫面。**

正式發佈時，以 GitHub Actions 的 tag 工作流程執行測試、建置及 `vpk upload github`。目前工作流程阻止向私人儲存庫發佈無法供用戶端更新的 Release。尚無舊版 Release 可做實際升級測試；發佈 v1.0.2 時，應以隔離的 v1.0.1 安裝測試強制升級。
