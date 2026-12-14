/**
 * 恐龍偵探！AI 即時出題 API 的前端呼叫模組。
 * 接到正式網站時，把這支檔案放進 app.js（或獨立引入），依下方「怎麼接」使用。
 *
 * API 網址：https://dino-detective-api.onrender.com
 */
const LIVE_API_BASE = "https://dino-detective-api.onrender.com";

/** 玩家 id：網頁第一次進入時產生，存在 sessionStorage，關閉分頁後重置。 */
function getPlayerId() {
  let id = sessionStorage.getItem("dd_player_id");
  if (!id) {
    id = "p" + crypto.randomUUID().replace(/-/g, "").slice(0, 20);
    sessionStorage.setItem("dd_player_id", id);
  }
  return id;
}

/**
 * 查詢玩家與全站剩餘題數，用於模式選擇畫面顯示「你還可以玩 N 題」
 * 和「今日額度已達上限」。API 連不上時回傳 null，呼叫端應視為
 * 「出題 API 暫時無法使用」。
 */
async function fetchLiveQuota() {
  try {
    const r = await fetch(`${LIVE_API_BASE}/quota/${getPlayerId()}`);
    if (!r.ok) return null;
    return await r.json(); // {player_left, site_left}
  } catch {
    return null;
  }
}

/**
 * 出一題。excludeBankIds 是本回合已經用過的題庫 id（讓改用題庫時不重複）。
 * 回傳的物件直接對應畫面：
 *   mode              "live"（AI 當場出題）或 "fallback"（改用題庫）
 *   statement, answer, explanation, sources   和題庫格式相同
 *   notice            只有 mode 為 fallback 時才有，要顯示給玩家看
 *                      （目前文字：「AI 出題時遇到一點小問題，這題改從題庫出。」）
 *   generation_log    評審檢視模式用，見下方 renderLiveLogHTML
 *   player_left       這次之後，這位玩家還剩幾題
 *
 * 失敗情況（throw）：
 *   {reason: "player"}  這位玩家 5 題已用完
 *   {reason: "site"}    全站今日額度已用完
 *   {reason: "network"} API 連不上或逾時（含 90 秒逾時）
 * 畫面收到 reason 時都應該改用題庫自己抽一題，並顯示對應文字
 * （文案見 claude/網站規格prompt-恐龍冷知識偵探社.md 第 5.1、5.6 節）。
 */
async function fetchLiveQuestion(excludeBankIds = []) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 90_000);
  try {
    const r = await fetch(`${LIVE_API_BASE}/question`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ player_id: getPlayerId(), seen_bank_ids: excludeBankIds }),
      signal: controller.signal,
    });
    if (r.status === 429) {
      const body = await r.json().catch(() => ({}));
      throw { reason: body.detail?.reason === "site" ? "site" : "player" };
    }
    if (!r.ok) throw { reason: "network" };
    return await r.json();
  } catch (e) {
    if (e && e.reason) throw e;
    throw { reason: "network" };
  } finally {
    clearTimeout(timeout);
  }
}

/**
 * 把 generation_log 轉成第 9.3 節「冷知識挑戰（即時模式）」面板要的 HTML。
 * 依賴頁面既有的 esc()、pj()、step()、jpWrap() 這幾個小工具函式。
 */
function renderLiveLogHTML(log) {
  if (!log) return jpWrap(`<pre>等待 AI 出題……</pre>`);
  let n = 1;
  let s = step(n++, "選中的資料",
    esc(`id：${log.source_doc_id}\n標題：${log.source_title}`), "", true);
  (log.attempts || []).forEach((a, i) => {
    const tag = log.attempts.length > 1 ? `（第 ${i + 1} 次）` : "";
    s += step(n++, "出題 agent" + tag, pj(a.gen),
      a.gen_tokens != null ? `${(a.gen_ms / 1000).toFixed(1)} 秒・${a.gen_tokens} tokens` : "");
    if (a.review) {
      s += step(n++, "審題 agent" + tag,
        `<span class="${a.review.verdict}">${a.review.verdict}</span>\n` + pj(a.review),
        a.review_tokens != null ? `${(a.review_ms / 1000).toFixed(1)} 秒・${a.review_tokens} tokens` : "");
    }
  });
  const result = log.status === "pass" ? "通過"
    : log.status === "timeout" ? "逾時，改由題庫提供"
    : log.status === "quota" ? "今日額度已用完，改由題庫提供"
    : log.status === "error" ? "發生錯誤，改由題庫提供"
    : "三次都未通過審題，改由題庫提供";
  s += step(n, "最後結果", esc(result), "", true);
  return jpWrap(s);
}

/* ============================================================
   怎麼接（正式網站的 app.js，取代目前視覺模型用假資料的版本）：

   1. startLive() 不變，但 loadLive() 改成：

      async function loadLive() {
        const q = S.quiz;
        q.loading = true; q.answered = false;
        renderQuiz();
        const usedIds = q.list.filter(x => x && x.id).map(x => x.id);
        try {
          const data = await fetchLiveQuestion(usedIds);
          q.list[q.idx] = data;               // 欄位已對應畫面需要的格式
          q.logs[q.idx] = data.generation_log;
          q.livePlaysLeft = data.player_left;
          if (data.mode === "fallback") showFallbackNotice(data.notice);
        } catch (e) {
          // player / site：停用即時模式按鈕，提示文字見規格 5.1 節
          // network：這一題直接從本機 D.question_bank 抽一題頂替，同樣顯示 notice
          handleLiveError(e);
        }
        q.loading = false;
        renderQuiz();
      }

   2. 進模式選擇畫面時用 fetchLiveQuota() 取代假的 q.livePlaysLeft 初始值，
      site_left 為 0 時等同 quota 的 quotaExceeded = true。

   3. quizJudgeHTML() 的即時模式分支，把 pj(a.gen.output) 那段改呼叫
      renderLiveLogHTML(q.logs[q.idx]) 即可，欄位名稱已經對齊。

   4. 答對/答錯畫面的來源連結：目前視覺模型示範資料用單數 item.source，
      正式資料（題庫與即時題一致）是陣列 item.sources，要改成逐一列出
      （規格 5.2 節：相同名稱只列一次）。
   ============================================================ */
