# 請款單產生器桌機版

Windows 桌機版使用原有請款單 HTML 邏輯，採 pywebview、PyInstaller `--onedir` 與 Velopack。目前版本為 **v1.0.8**，使用附件提供的發票金幣圖示；轉檔時裁掉透明留白，讓圖案顯示更大。Setup EXE 會先讓使用者選擇安裝資料夾，再把路徑交給 Velopack 安裝；後續自動更新沿用選定位置。安裝完成或自動更新重新啟動時，桌面與開始選單捷徑的圖示會指向已安裝的發票金幣圖示檔。強制更新不支援可攜版。Excel 只在記憶體中解析；輸出的 Excel／PDF 由使用者自行選擇儲存，程式不保留完整匯入檔或 RAW DATA。內嵌示範工作簿已從桌機版移除。

若在已有安裝的電腦上改選新位置，安裝介面會提醒使用者；原安裝資料夾不會自動刪除，應先確認新版本可用再處理。

v1.0.5 及更早的桌機版「立即更新」按鈕未正確綁定點擊事件，須手動執行一次 v1.0.8 Setup；之後的版本可從程式內更新。

啟動檢查直接讀取公開 Release 的最新 `releases.win.json`，避免先查詢 GitHub Releases 清單；每次啟動仍即時連線驗證。發現新版後由 GitHub 來源依檔名下載，以免發佈期間最新 Release 切換造成下載失敗。

更新下載在背景執行；下載視窗的百分比、容量、速度與剩餘時間由 Velopack 正在寫入的 `.partial` 檔案實際容量計算，完成下載後切換到驗證與安裝狀態。進度條僅以 CSS 平滑顯示測得值，不模擬下載進度。為使總容量與位元組進度一致，客戶端下載完整更新套件。

## 開發

1. 安裝 Python 3.14、.NET SDK 與 Microsoft Edge WebView2 Runtime。
2. `python -m venv .venv`
3. `.venv\Scripts\python -m pip install -r requirements.txt`
4. `.venv\Scripts\python desktop_app.py`
5. `.\build.ps1` 建立 `Releases` 中的安裝程式與更新套件。

啟動時先檢查最新版本，檢查完成且目前已是最新版才開放請款操作。發現新版時強制下載並安裝；離線、檢查失敗或下載失敗時維持鎖定，使用者只能重試或關閉。只有透過 Velopack Setup 安裝的版本才能接收後續更新；既有 HTML 版須安裝一次桌機版。使用者資料不寫入安裝目錄。更新來源與版本在 `version.py` 設定；公開安裝包與更新資訊存放於 `jaytwn6210/perfectlink-invoice-releases`，程式碼儲存庫維持私人。

若電腦上已有 v0.1.0 安裝版，須手動執行一次目前最新版 Setup：v0.1.0 仍指向舊的私人更新來源，無法靠新 Release 自行切換。已安裝 v1.0.1 之後版本的使用者可透過公開更新來源升級到 v1.0.8。更新檢查功能不能遠端關閉尚未進入新更新頻道的舊程式。

正式發佈時，GitHub Actions 的 tag 工作流程會執行測試與建置並保留成品；具公開 Release 寫入權限的維護者可在本機執行 `./publish.ps1 -Publish`，此腳本會重新測試、建置並使用目前 `gh` 登入將 Setup、完整更新包及 feed 上傳到公開儲存庫。勿把 GitHub 權杖寫進程式或原始碼。v1.0.1 已有公開 Release；若環境中已有使用者安裝，請勿碰觸其安裝來測試。可在獨立 Windows 測試環境安裝 v1.0.1，再驗證升級到 v1.0.2。
