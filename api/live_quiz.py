"""恐龍偵探！AI 即時出題核心。

流程：隨機選一篇 live_docs → 出題 agent → 程式檢查 → 審題 agent，
不通過就帶著退回理由重寫，最多重試 MAX_RETRY 次；仍失敗或時間用完時，從題庫抽一題。
出題與審題的指示、程式檢查與 Notebook 2 相同。
"""
import json
import os
import random
import re
import time

GEN_MODEL = "groq:openai/gpt-oss-120b"
REV_MODEL = "groq:openai/gpt-oss-20b"
GEN_TEMPERATURE = 0.8
REV_TEMPERATURE = 0.0
REASONING_EFFORT = os.environ.get("REASONING_EFFORT", "low")
MAX_RETRY = 2
MAX_LEN = 20
TIMEOUT = 30            # 單次呼叫逾時秒數
TIME_BUDGET = 60        # 一題的總時間上限（秒），超過就改用題庫
LIVE_FIELDS = ["statement", "answer", "explanation", "quote"]

GEN_SYSTEM = """你是「恐龍偵探！」網站的冷知識出題者。只能根據使用者提供的資料出題，不能使用資料以外的知識。

好題目的標準：一般人讀了會想「真的假的？」，知道答案後會覺得有趣或學到東西。

規則：
1. statement：用繁體中文寫一句 20 字以內（含標點）的完整敘述，給一般大眾看。
2. 選題：優先選資料中令人意外、和一般印象不同的事實，例如「常見的錯誤說法」、冷知識、特殊特徵、和恐龍的關係。單純的體長、體重、年代數字，除非本身就令人驚訝，否則不要出。
3. 真題：敘述必須由資料中的某一句直接支持。
4. 假題：錯誤必須是實質的、一般人可能真的會相信的說法，答錯的人看了解釋會改變原本的想法。做法依優先順序：
   (1) 把資料中「常見的錯誤說法」直接寫成敘述。
   (2) 把類群、時代、地點、特徵換成明顯不同的選項，例如把「不是恐龍」寫成「是恐龍」、把白堊紀寫成侏羅紀、把有羽毛寫成只有鱗片。
   (3) 數字只有在差距大到改變結論時才能改，例如把「火雞大小」寫成「和成人一樣高」。不能只做小幅改動，例如三倍改成四倍、12 公尺改成 15 公尺。
   改過的內容必須和資料明確矛盾，不能寫資料沒提到的事。
5. explanation：2 到 4 句，沒有字數限制，語氣輕鬆有趣。先說明真假，再寫出正確的內容；假題要說清楚正確的說法是什麼。只能使用資料中的內容。
6. quote：從資料中逐字複製支持判斷的那一句，不可改動任何字。

只輸出一個 JSON 物件，不要有其他文字：
{"statement": "冷知識敘述", "answer": true, "explanation": "解釋", "quote": "資料中的原句", "source_doc_id": "資料 id"}"""

REV_SYSTEM = """你是嚴格的事實查核員，只根據使用者提供的資料判斷，不使用資料以外的知識。逐項檢查題目：

1. answer_correct：依資料，敘述的真假是否和 answer 一致。真題必須有資料直接支持；假題必須和資料明確矛盾，資料沒提到的內容不算假。
2. quote_found：quote 是否逐字出現在資料中，而且確實支持這個判斷。
3. unambiguous：敘述是否只有一種理解方式，不會因為措辭模糊而真假兩可。
4. readable：statement 是否為通順的繁體中文、一般大眾看得懂；explanation 是否和 answer 一致，並寫出正確的內容。字數由程式另外檢查，這一項不檢查字數，explanation 也沒有字數限制。
5. worthwhile：是否值得當題目。假題的錯誤必須是實質的、一般人可能相信的說法；如果只是把數字小幅改動（例如三倍改成四倍、12 公尺改成 15 公尺），或錯誤小到答對答錯都學不到東西，判為 false。真題如果只是平淡的數字資料、沒有任何令人意外之處，也判為 false。

五項都通過，verdict 才是 "pass"，否則是 "fail"。reasons 用繁體中文逐項說明；fail 時要具體指出問題和修改方向。

只輸出一個 JSON 物件，不要有其他文字：
{"verdict": "pass", "reasons": ["說明"], "checks": {"answer_correct": true, "quote_found": true, "unambiguous": true, "readable": true, "worthwhile": true}}"""


class QuotaExhausted(Exception):
    """Groq 額度用完（每分鐘或每日上限），即時模式不等待，直接改用題庫。"""


def gen_user_msg(doc, want_true, feedback):
    parts = [f"資料（doc_id：{doc['id']}，標題：{doc['title']}）：\n{doc['content']}",
             f"這一題要寫：{'真題（answer 為 true）' if want_true else '假題（answer 為 false）'}。"]
    if feedback:
        parts.append("上一版被審題退回。\n上一版：" + json.dumps(feedback["draft"], ensure_ascii=False)
                     + "\n退回理由：\n" + "\n".join(f"- {r}" for r in feedback["reasons"])
                     + "\n請修正後重寫。")
    return "\n\n".join(parts)


def rev_user_msg(doc, draft):
    shown = {k: draft.get(k) for k in LIVE_FIELDS}
    return (f"資料（doc_id：{doc['id']}，標題：{doc['title']}）：\n{doc['content']}\n\n"
            f"待審題目：\n{json.dumps(shown, ensure_ascii=False, indent=1)}")


_client = None


def groq_llm(model, system, user, temperature):
    """呼叫 Groq，回傳 (文字, 毫秒, token 數)。逾時、502、503 重試一次；額度用完丟出 QuotaExhausted。"""
    global _client
    if _client is None:
        import aisuite as ai
        _client = ai.Client()
    kwargs = dict(model=model, temperature=temperature, timeout=TIMEOUT,
                  reasoning_effort=REASONING_EFFORT,
                  messages=[{"role": "system", "content": system},
                            {"role": "user", "content": user}])
    for attempt in range(2):
        t0 = time.time()
        try:
            try:
                resp = _client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
            except Exception as e:
                if "response_format" in str(e) or ("json" in str(e).lower() and "400" in str(e)):
                    resp = _client.chat.completions.create(**kwargs)
                else:
                    raise
            usage = getattr(resp, "usage", None)
            return (resp.choices[0].message.content or "", int((time.time() - t0) * 1000),
                    getattr(usage, "total_tokens", None) if usage else None)
        except Exception as e:
            msg = str(e).lower()
            if "429" in msg or "rate limit" in msg or "rate_limit" in msg:
                raise QuotaExhausted(str(e)[:300])
            if attempt == 0 and any(k in msg for k in ["timeout", "timed out", "502", "503"]):
                continue
            raise


def parse_json(text):
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


_s2t = None
ALLOWED = set("台")


def simplified_chars(text):
    global _s2t
    if _s2t is None:
        from opencc import OpenCC
        _s2t = OpenCC("s2tw")
    conv = _s2t.convert(text)
    return sorted({a for a, b in zip(text, conv) if a != b and a not in ALLOWED})


def code_checks(doc, draft):
    quote = (draft.get("quote") or "").strip().rstrip("。")
    statement = draft.get("statement") or ""
    texts = " ".join(str(draft.get(k, "")) for k in ["statement", "explanation"])
    simp = simplified_chars(texts)
    return {
        "quote_in_doc": bool(quote) and quote in doc["content"],
        "length_ok": 0 < len(statement) <= MAX_LEN,
        "statement_length": len(statement),
        "simplified_chars": simp,
        "fields_ok": isinstance(draft.get("answer"), bool) and all(draft.get(k) for k in ["statement", "explanation", "quote"]),
    }


def sources_for_quote(doc, quote):
    q = (quote or "").strip().rstrip("。")
    for line in doc.get("lines", []):
        if q and (q in line["text"] or line["text"].rstrip("。") in q) and line["sources"]:
            return line["sources"]
    return [doc["source"]]


def make_question(doc, want_true, llm=groq_llm, deadline=None):
    """回傳 {"status": "pass"|"fail"|"timeout", "draft", "attempts"}。額度用完時丟出 QuotaExhausted。"""
    attempts, feedback = [], None
    for _ in range(MAX_RETRY + 1):
        if deadline and time.time() > deadline:
            return {"status": "timeout", "draft": None, "attempts": attempts}
        text, ms, tok = llm(GEN_MODEL, GEN_SYSTEM, gen_user_msg(doc, want_true, feedback), GEN_TEMPERATURE)
        draft = parse_json(text)
        rec = {"gen": draft, "gen_ms": ms, "gen_tokens": tok}
        if draft is None:
            rec.update(review={"verdict": "fail", "reasons": ["出題 agent 的輸出不是合法 JSON"]},
                       review_ms=0, review_tokens=0)
            attempts.append(rec)
            feedback = {"draft": (text or "")[:500], "reasons": ["輸出必須是合法 JSON"]}
            continue
        draft["source_doc_id"] = doc["id"]
        checks = code_checks(doc, draft)
        rec["code_checks"] = checks
        if deadline and time.time() > deadline:
            attempts.append(rec)
            return {"status": "timeout", "draft": None, "attempts": attempts}
        text, ms, tok = llm(REV_MODEL, REV_SYSTEM, rev_user_msg(doc, draft), REV_TEMPERATURE)
        review = parse_json(text) or {"verdict": "fail", "reasons": ["審題 agent 的輸出不是合法 JSON"]}
        rec.update(review=review, review_ms=ms, review_tokens=tok)
        attempts.append(rec)

        reasons = list(review.get("reasons", []))
        if draft.get("answer") is not want_true:
            reasons.append(f"這一題要求寫{'真題' if want_true else '假題'}，answer 卻是 {draft.get('answer')}")
        if not checks["quote_in_doc"]:
            reasons.append("程式檢查：quote 沒有逐字出現在資料中")
        if not checks["fields_ok"]:
            reasons.append("程式檢查：欄位不完整或 answer 不是 true/false")
        if not checks["length_ok"]:
            reasons.append(f"程式檢查：敘述有 {checks['statement_length']} 字，超過 {MAX_LEN} 字上限，請縮短")
        if checks["simplified_chars"]:
            reasons.append("程式檢查：出現簡體字 " + "".join(checks["simplified_chars"]) + "，請改用繁體字")
        passed = (review.get("verdict") == "pass" and draft.get("answer") is want_true
                  and checks["quote_in_doc"] and checks["fields_ok"] and checks["length_ok"]
                  and not checks["simplified_chars"])
        if passed:
            return {"status": "pass", "draft": draft, "attempts": attempts}
        feedback = {"draft": draft, "reasons": reasons}
    return {"status": "fail", "draft": None, "attempts": attempts}


def live_question(docs, bank, rng=random, llm=groq_llm, exclude_bank_ids=()):
    """即時模式出一題。回傳網站要顯示的題目（欄位與題庫一致）加上 mode 與 generation_log。"""
    doc = rng.choice(docs)
    want_true = rng.random() < 0.5
    t0 = time.time()
    error = None
    try:
        result = make_question(doc, want_true, llm=llm, deadline=t0 + TIME_BUDGET)
    except QuotaExhausted as e:
        result, error = {"status": "quota", "draft": None, "attempts": []}, str(e)
    except Exception as e:
        result, error = {"status": "error", "draft": None, "attempts": []}, f"{type(e).__name__}: {str(e)[:200]}"

    log = {"source_doc_id": doc["id"], "source_title": doc["title"], "want_true": want_true,
           "status": result["status"], "total_ms": int((time.time() - t0) * 1000),
           "attempts": result["attempts"]}
    if error:
        log["error"] = error

    if result["status"] == "pass":
        d = result["draft"]
        return {"mode": "live", "statement": d["statement"], "answer": d["answer"],
                "explanation": d["explanation"], "sources": sources_for_quote(doc, d["quote"]),
                "quote": d["quote"], "generation_log": log}

    pool = [q for q in bank if q.get("id") not in set(exclude_bank_ids)] or bank
    q = rng.choice(pool)
    return {"mode": "fallback", "notice": "AI 出題時遇到一點小問題，這題改從題庫出。",
            **{k: v for k, v in q.items() if k != "generation_log"}, "generation_log": log}
