# 恐龍偵探！

用 AI 挖掘恐龍真相的互動網站：判斷恐龍冷知識的真假，找出 AI 畫錯的恐龍。

**網站：https://sara77-tw.github.io/dino-detective/**

TAICA「生成式AI：文字與圖像生成的原理與實務」期末專案，國立臺北大學 陳曉樂

## 使用的模型

| 模型 | 用途 |
|---|---|
| gpt-oss-120b（Groq） | 出題 |
| gpt-oss-20b（Groq） | 審題 |
| ChatGPT | 生成恐龍圖片 |
| EmbeddingGemma 2 | 檢索測試 |

## 從哪裡看起

| 想看的內容 | 位置 |
|---|---|
| 出題與審題程式 | [notebooks/02_generate_questions.ipynb](notebooks/02_generate_questions.ipynb) |
| 檢索測試 | [notebooks/01_build_index.ipynb](notebooks/01_build_index.ipynb) |
| 人工審題紀錄 | [questions/人工審題紀錄.md](questions/人工審題紀錄.md) |
| 恐龍資料庫 | [db/](db/) |
| 資料來源 | [docs/全部來源.md](docs/全部來源.md) |
| 生圖提示詞 | [ai_outputs/](ai_outputs/) |
| 即時出題 API | [api/](api/) |

## AI 協助說明

- **題目**：AI 出題並審題，再由人工逐題審核，另有 20 題由人工撰寫。
- **圖片**：ChatGPT 生成，人工對照資料後挑選。
- **程式、資料整理與提示詞**：Claude 協助完成，人工檢查。
