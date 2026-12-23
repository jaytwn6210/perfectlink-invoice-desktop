# 請款單產生器｜整合流程

Windows 整合版 v1.0.2 先依 Contract No 從指定 Excel 擷取資料，再進入原有請款作業。使用者可選資料夾及檔案、輸入開啟密碼、設定擷取欄位、貼上多筆合約號碼，並匯出 Excel。來源儲存格的註備內容與作者會隨已選欄位匯出。擷取頁有公司抬頭；右上角在版本檢查後顯示更新通道的最新版本。

整合版的安裝識別為 Perfectlink.InvoiceWorkflow，更新來源為本程式碼倉庫的公開 GitHub Releases。第一版仍使用 Perfectlink.InvoiceDesktop 和原有的 perfectlink-invoice-releases 倉庫，兩條通道互不覆蓋。首次使用整合版須執行一次 Setup；第一版已安裝程式不會自動切換到整合版。整合版目前沿用強制更新政策：啟動後檢查版本，離線或檢查失敗時只能重試或關閉。

來源 Excel 僅供唯讀擷取。程式不永久儲存原始檔或完整 RAW DATA；來源路徑、欄位設定與 Windows DPAPI 保護的密碼存放於使用者的 %APPDATA%\PerfectlinkInvoice\prep_settings.json，不在安裝目錄內。當次擷取結果僅存在記憶體，重啟即清空。

## 建置與發佈

1. 安裝 Python 3.14、.NET 10 SDK、Node.js 及 Microsoft Edge WebView2 Runtime。
2. 執行 python -m venv .venv，再執行 .venv\Scripts\python -m pip install -r requirements.txt。
3. 執行 .venv\Scripts\python -m unittest discover -s tests -v 和 node tests/test_gate.cjs。
4. 執行 .\build.ps1，在 Releases\Workflow 建立 Setup、完整更新套件與 feed。
5. 推送 workflow-v<version> 標籤後，GitHub Actions 會重新測試、建置並發佈此獨立通道的 Release。也可執行 .\publish.ps1 -Publish 手動發佈已核對的版本。

安裝包和更新套件目前未簽章。第一個整合版沒有先前整合版可執行跨版本升級測試。
