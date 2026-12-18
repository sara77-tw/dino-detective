# 恐龍偵探！期末專題

TAICA「生成式AI：文字與圖像生成的原理與實務」期末專題，作者 Sara（陳曉樂）。12/22 繳交專案簡報 PDF，首頁附三分鐘內的 YouTube 介紹影片連結。

## 網站架構
- 靜態網站，部署到 GitHub Pages。以視覺模型 `恐龍偵探_視覺模型.html`（在 dina_data 的上一層資料夾）為基礎，把示範資料換成讀取 `web_data/` 的 JSON。
- AI 即時出題由 Render 上的出題 API 提供（原規劃用 Hugging Face Space，因免費方案需 PRO 而改用 Render，程式在 `api/`）：隨機選一篇 `live_docs.json` 的資料 → 出題 agent → 審題 agent，最多重試 2 次，仍不通過就改從題庫抽題。API 也負責每位玩家 5 題與全站每日額度。網址：https://dino-detective-api.onrender.com
- 其他功能（一般模式、生圖對不對、恐龍歷史、比較器）都在瀏覽器內完成，不呼叫 AI。
- 事先產出（出題、審題、時間線介紹、評估）在 Colab notebook 中執行。
- LLM：AISuite + Groq。Embedding：EmbeddingGemma + FAISS，只用在 Colab 的評估（純 LLM 與 LLM 加 RAG 的比較）。
- 生圖：Sara 用 ChatGPT 生成，Claude 只寫提示詞。

## 資料夾
- `db/`：主資料庫。`species_db.json`（30 筆：時間線物種 20、現存古老生物標記 10）、`eras_db.json`（25 筆），以及 `validate.py`。
- `content/`：事先寫好的內容，例如 `era_notes.json`（7 張時代介紹卡）。
- `tools/`：`convert.py`（db 與 content → web_data）、`collect_sources.py`（整理全部來源）。
- `tools/globe/`：恐龍地圖的資料工具（PaleoDEM 下載、PBDB 候選採集點、古座標換算、地球貼圖）。
- `globe_work/`：恐龍地圖的核對清單與選擇檔。
- `sources/paleodem/`：PaleoDEM 原始檔，不進 git。
- `web_data/`：網站讀取的資料，一律由程式產生，不要手改。
- `ai_outputs/`：AI 產生、經人工檢查的內容，例如 `intros.json`。
- `docs/`：資料庫格式規格、資料來源清單、全部來源。
- `image_check/`：生圖對錯的查證紀錄。
- `sources/papers/`：論文 PDF，不進 git。
- `api/`：即時出題 FastAPI（`app.py`、`live_quiz.py`），部署在 Render。
- `_其他作業/`：其他作業，與本專題無關，不進 git，不要修改。

## 指令
- 驗證資料庫：`cd db && python3 validate.py`，必須 ERROR 0、TODO 0。
- 產生網站資料：`python3 tools/convert.py`
- 整理來源：`python3 tools/collect_sources.py`
- 改過 db 或 content 之後，三個都要依序重跑。
- 恐龍地圖：`download_paleodem.py` → `pbdb_candidates.py` → Sara 在 `globe_work/site_choices.json` 選採集點 → `apply_sites.py`（先不加參數核對，再加 `--write`）→ `paleo_coords.py` → `make_textures.py`，都在 `tools/globe/` 中。產地的 `site` 改過後要重跑 `paleo_coords.py`。
- 陸塊名稱：在 `content/continent_labels.json` 寫名稱與現代錨點 → `python3 tools/globe/continent_labels.py`（輸出程式產生的 `content/continent_label_coords.json`）→ `convert.py`。

## 資料規則
- 資料庫是唯一準則。網站規格或視覺模型和資料庫不一致時，以資料庫為準。
- 每一項事實都要有來源，並盡量使用多種來源。維基百科中沒有附引用的句子，要另找來源，找不到就刪掉。
- 不能自己計算數字。單位換算可以，但要保留原始單位。
- 優先使用較新的資料，引用舊文獻時要註明。
- 來源只給地質年代階段時，用 ICS v2026/06 換算，並在 `basis` 記錄依據。
- 分類層級依一般人說這個名字時指的對象：類群名稱用類群，鸚鵡螺、銀杏、鴨嘴獸用屬。
- 修改資料庫的流程：查證 → 列表給 Sara 看 → 她確認後才寫入 → 跑 validate。已經確定的規則直接套用，不用再問。
- 只有出題與生圖會用到的資料需要嚴格查證；時代介紹這類事先做好的內容，直接和 Sara 討論文字後放上去。
- 「地球 46 億年」和一天比喻中的具體時刻（10:48、11:39）要保留。

## 已確定的決定
- 題庫定稿 86 題（真 45、假 41），由 140 題候選經 Sara 審題、改寫而成。定稿以 Claude Doc「恐龍偵探！題庫定稿」為準：匯出 markdown 存成 `questions/題庫定稿_doc匯出.md`，再跑 `python3 tools/sync_from_doc.py` 重建 `web_data/question_bank.json` 與 `questions/題庫定稿清單.md`。文件的表格有「分類」欄（常見恐龍、其他古生物、時代知識），對應 `category`，供冷知識總覽分類；題目卡片沒有標題，只顯示敘述；來源在卡片上只顯示簡短名稱（`source_label`），完整標題與網址留在 `sources`。
- 比較器只由程式計算，不用 AI 說明。
- 不新增石炭紀、新近紀的物種；鱷魚和科摩多巨蜥已刪除。
- 恐龍地圖：地圖為寒武紀 520、古生代 300、三疊紀 220、侏羅紀 150、白堊紀 70、新生代 50 百萬年前與現代；標示時間線 20 種生物的主要產地（每筆 `fossil_locations` 一個代表採集點，模式標本產地優先）；產地只在所屬時期的地圖上可以點選，其他時期為灰點，現代地圖不放標記；古座標存在程式產生的 `db/paleo_coords.json`，不寫入 species_db。
- 地圖限定物種 11 種（奇蝦、怪誕蟲、海口魚、中龍、舌羊齒、鄧氏魚、水龍獸、腔骨龍、巴基鯨、達爾文猴、龍王鯨）：`usage` 全部為 false，只出現在恐龍地圖，資訊卡片同其他物種但沒有圖，不進時間線、比較器與題庫。

## 寫作與溝通
- 只用繁體中文，禁止簡體字。不用 emoji。語氣理性，不要附和。
- 指示不完整或不清楚時，先問再做。
- 檔案裡只放給讀者看的文字。修改說明寫在對話裡，不寫進檔案。

## 安全
- Groq key 等金鑰不能寫進任何檔案或 commit。Colab 用「密鑰」，Render 用 Environment Variables（由 Sara 自己在 Render 後台輸入），本機用 `.env`（已在 .gitignore）。
- 不刪除檔案；需要刪除時先問 Sara。
