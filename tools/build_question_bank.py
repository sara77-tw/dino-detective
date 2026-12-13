"""依候選題、人工審題紀錄與人工修改內容，產生網站題庫 web_data/question_bank.json 與審閱用清單。"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "questions"))
from human_edits import EDITS, NEW, EXTRA_SOURCES  # noqa: E402

docs = {d["id"]: d for d in json.loads((ROOT / "web_data/live_docs.json").read_text(encoding="utf-8"))}
by_title = {d["title"]: d for d in docs.values()}
cands = {}
for line in (ROOT / "questions/candidates.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    cands[r["plan_id"]] = r
record = (ROOT / "questions/人工審題紀錄.md").read_text(encoding="utf-8")
deleted = set(re.findall(r"^\| (c\d{3}) \| [^|]*\|\n", record, re.M))
edited = {m[0]: (m[1].strip(), m[2] == "真")
          for m in re.findall(r"^\| (c\d{3}) \|[^|]*\|([^|]*)\| (真|假) \|", record, re.M)}


def line_for(doc, key):
    for ln in doc["lines"]:
        if key in ln["text"]:
            return ln
    raise KeyError(f"{doc['title']}：找不到含「{key}」的資料行")


def sources_for_quote(doc, quote):
    q = (quote or "").strip().rstrip("。")
    for ln in doc["lines"]:
        if q and (q in ln["text"] or ln["text"].rstrip("。") in q) and ln["sources"]:
            return ln["sources"]
    return [doc["source"]]


bank = []
for pid in sorted(cands):
    r = cands[pid]
    if pid in deleted or (r["status"] != "pass" and pid not in edited):
        continue
    d = r["draft"] or {}
    first = r["attempts"][0]["gen"]["output"] or {}
    log = {
        "source_doc_id": r["doc_id"],
        "draft": {k: first.get(k) for k in ["statement", "answer", "explanation", "quote"]},
        "attempts": [{"gen": a["gen"]["output"], "gen_ms": a["gen"]["ms"], "gen_tokens": a["gen"]["tokens"],
                      "review": a["review"]["output"], "review_ms": a["review"]["ms"],
                      "review_tokens": a["review"]["tokens"]} for a in r["attempts"]],
        "reviews": [{"verdict": a["review"]["output"].get("verdict"),
                     "reasons": a["review"]["output"].get("reasons", [])} for a in r["attempts"]],
    }
    if pid in edited:
        statement, answer = edited[pid]
        title, key, card, diff, expl = EDITS[pid]
        ln = line_for(by_title[title], key)
        if pid in EXTRA_SOURCES and not ln["sources"]:
            sources = EXTRA_SOURCES[pid]
        else:
            sources = (ln["sources"] or [by_title[title]["source"]]) + EXTRA_SOURCES.get(pid, [])
        if not ln["sources"] and pid not in EXTRA_SOURCES:
            print(f"{pid}：資料行沒有個別來源，暫用整篇的主要來源")
        log["source_excerpt"] = ln["text"]
        log["human_edit"] = f"敘述由「{d.get('statement')}」改為「{statement}」，解釋與標題依修改後的敘述重寫"
    else:
        statement, answer = d["statement"], d["answer"]
        card, diff, expl = d.get("card_title"), d.get("difficulty"), d["explanation"]
        sources = sources_for_quote(docs[r["doc_id"]], d.get("quote"))
        log["source_excerpt"] = d.get("quote")
        log["human_edit"] = "未修改"
    bank.append({"candidate_id": pid, "card_title": card, "statement": statement, "answer": answer,
                 "explanation": expl, "source": sources[0], "sources": sources, "difficulty": diff,
                 "generation_log": log})

for nid, (statement, answer, title, key, card, diff, expl) in NEW.items():
    ln = line_for(by_title[title], key)
    bank.append({"candidate_id": nid, "card_title": card, "statement": statement, "answer": answer,
                 "explanation": expl, "source": ln["sources"][0], "sources": ln["sources"], "difficulty": diff,
                 "generation_log": {"source_doc_id": by_title[title]["id"], "source_excerpt": ln["text"],
                                    "draft": None, "attempts": [], "reviews": [], "human_edit": "人工新增"}})

for i, q in enumerate(bank, 1):
    q["id"] = f"q{i:03d}"
bank = [{"id": q.pop("id"), **q} for q in bank]

(ROOT / "web_data/question_bank.json").write_text(json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf-8")

md = ["# 題庫定稿清單", "", f"共 {len(bank)} 題：真 {sum(q['answer'] for q in bank)} 題、假 {sum(not q['answer'] for q in bank)} 題。", ""]
for q in bank:
    tag = "（人工新增）" if q["candidate_id"].startswith("n") else ("（已修改）" if q["generation_log"]["human_edit"] != "未修改" else "")
    md += [f"## {q['id']}　{q['candidate_id']}{tag}", "",
           f"- 卡片標題：{q['card_title']}",
           f"- 敘述：{q['statement']}",
           f"- 答案：{'真' if q['answer'] else '假'}　難度：{q['difficulty']}",
           f"- 解釋：{q['explanation']}",
           "- 來源：" + "；".join(s["title"] for s in q["sources"]), ""]
(ROOT / "questions/題庫定稿清單.md").write_text("\n".join(md), encoding="utf-8")
print(f"題庫 {len(bank)} 題：真 {sum(q['answer'] for q in bank)}、假 {sum(not q['answer'] for q in bank)}")
