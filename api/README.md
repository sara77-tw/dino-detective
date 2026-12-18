# 即時出題 API

恐龍偵探！期末專題的 AI 即時出題後端，部署在 Render（原規劃用 Hugging Face Space，因免費方案需要 PRO 而改用 Render）。

## 端點
- `GET /`：狀態檢查，GitHub Actions 喚醒排程打這個端點。
- `GET /quota/{player_id}`：查玩家今天剩餘題數。
- `POST /question`：出一題，body 為 `{"player_id": "...", "seen_bank_ids": [...]}`。

## 環境變數（在 Render 的 Environment 設定頁加入，不寫進檔案）
- `GROQ_API_KEY`：Groq 金鑰。
- `ALLOWED_ORIGINS`：允許呼叫的網域，逗號分隔，預設已包含 localhost:8000 和 sara77-tw.github.io。
- `DATA_BASE_URL`：讀取題庫與資料的網址，預設讀 GitHub main 的 raw 內容。
- `PER_PLAYER`、`DAILY_LIMIT`：每位玩家、全站每日即時出題上限。
- `LOG_WEBHOOK_URL`、`LOG_SECRET`：把通過審題的 AI 題目送到 Google 試算表（Apps Script 網頁應用程式網址與共用密碼）；沒設定就不記錄。
- `REASONING_EFFORT`：gpt-oss 的思考程度，預設 low。
