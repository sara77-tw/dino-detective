"""從 Claude Doc 匯出的題庫定稿（markdown）重建 web_data/question_bank.json。
文件是題目、答案、難度、解釋、來源的唯一依據；網址與 generation_log 沿用舊題庫。"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "questions/題庫定稿_doc匯出.md"
BANK = ROOT / "web_data/question_bank.json"

CATEGORIES = ["常見恐龍", "其他古生物", "時代知識"]

NEW_URLS = {
    "Cosmos / ConnectSci (2024). Biggest find of Triceratops fossils proves they were social dinosaurs":
        "https://connectsci.au/news/news-parent/3704/Biggest-find-of-Triceratops-fossils-proves-they",
    "Guinness World Records: Largest mammal on land":
        "https://www.guinnessworldrecords.com/world-records/70471-largest-mammal-on-land-largest-ungulate",
    "Wikipedia: Largest and heaviest animals":
        "https://en.wikipedia.org/wiki/Largest_and_heaviest_animals",
    "Australian Museum: The living dinosaurs":
        "https://australian.museum/learn/dinosaurs/the-living-dinosaurs/",
    "Natural History Museum: What were the first birds like?":
        "https://www.nhm.ac.uk/discover/what-were-the-first-birds-like.html",
    "Science Museum of Minnesota: Triceratops":
        "https://new.smm.org/dino-days/battle/triceratops",
    "Denver Museum of Nature & Science (2026). When Triceratops dreams come true":
        "https://dmns.org/catalyst/spring-2026/when-triceratops-dreams-come-true/",
    "Earth@Home: Paleontology vs archaeology: What is the difference?":
        "https://earthathome.org/quick-faqs/paleontology-vs-archaeology/",
    "National Park Service, Dinosaur National Monument: Paleontology":
        "https://www.nps.gov/dino/learn/nature/paleontology.htm",
}

def strip_note(t):
    return re.sub(r"（[^（）]*(（[^（）]*）[^（）]*)*）\s*$", "", t).strip()

def split_sources(cell):
    parts, depth, cur = [], 0, ""
    for ch in cell:
        if ch == "（": depth += 1
        if ch == "）": depth -= 1
        if ch == "；" and depth == 0:
            parts.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip(): parts.append(cur.strip())
    return parts

def label_of(title):
    t = strip_note(title)
    m = re.match(r"^([^,，、]+?),\s*[A-Z][^()]*?\((\d{4})\)", t)        # 英文論文
    if m:
        many = "et al." in t.split("(")[0] or t.split("(")[0].count("&") or t.split("(")[0].count(".,") > 1
        return f"{m.group(1)}{' 等人' if many else ''} ({m.group(2)})"
    m = re.match(r"^(.+?)\s*\((\d{4})\)[\.。，,]", t)                  # 機構 (年).
    if m:
        return m.group(1).strip()
    m = re.match(r"^([^:：]+)[:：]", t)                                  # 機構: 標題
    if m:
        return m.group(1).strip()
    return t

LABEL_FIX = {
    "Naish, D.": "Naish",
    "維基百科": "Wikipedia",
    "Natural History Museum, Dino Directory": "Natural History Museum",
    "American Museum of Natural History, OLogy": "American Museum of Natural History",
    "Smithsonian Ocean Portal": "Smithsonian Ocean",
    "Digital Atlas of Ancient Life（Paleontological Research Institution）": "Digital Atlas of Ancient Life",
}

def short_label(title):
    if title.startswith("Osterloff, E. Natural History Museum"):
        return "Natural History Museum"
    lab = label_of(title)
    return LABEL_FIX.get(lab, lab)

def norm(t):
    return strip_note(t).replace(" ", "")

def main():
    old = {q["id"]: q for q in json.load(open(BANK, encoding="utf-8"))}
    all_srcs = {norm(s["title"]): s for q in old.values() for s in q.get("sources", [])}
    rows, section, cols = [], None, None
    for line in open(DOC, encoding="utf-8"):
        if line.startswith("## 真題"): section = True
        elif line.startswith("## 假題"): section = False
        if line.startswith("| 編號"):
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.match(r"^\|\s*(q\d{3})\s*\|(.*)\|\s*$", line)
        if m and section is not None:
            cells = dict(zip(cols, [m.group(1)] + [c.strip() for c in m.group(2).split("|")]))
            rows.append((m.group(1), section, cells["敘述"], cells["難度"], cells["解釋"], cells["來源"], cells["分類"]))
    bank, problems = [], []
    for qid, ans, stmt, diff, expl, src_cell, cat in rows:
        if cat not in CATEGORIES:
            problems.append(f"{qid} 分類不在清單內：{cat}")
        prev = old.get(qid, {})
        old_srcs = {norm(s["title"]): s for s in prev.get("sources", [])}
        sources = []
        for title in split_sources(src_cell):
            hit = old_srcs.get(norm(title)) or all_srcs.get(norm(title))
            url = hit["url"] if hit else NEW_URLS.get(strip_note(title))
            if not url:
                problems.append(f"{qid} 找不到網址：{title}")
            sources.append({"label": short_label(title), "title": strip_note(title), "url": url})
        labels = list(dict.fromkeys(x["label"] for x in sources))
        q = {"id": qid, "statement": stmt, "answer": ans, "category": cat, "difficulty": diff,
             "explanation": expl, "source_label": "、".join(labels), "sources": sources}
        if prev.get("generation_log"):
            q["generation_log"] = prev["generation_log"]
            q["candidate_id"] = prev.get("candidate_id")
        else:
            q["generation_log"] = {"human_edit": "人工新增"}
        bank.append(q)
    bank.sort(key=lambda q: q["id"])
    if problems:
        print("\n".join(problems)); sys.exit(1)
    json.dump(bank, open(BANK, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_list(bank)
    t = sum(q["answer"] for q in bank)
    from collections import Counter
    print(f"題庫 {len(bank)} 題：真 {t}、假 {len(bank)-t}；難度 {dict(Counter(q['difficulty'] for q in bank))}；分類 {dict(Counter(q['category'] for q in bank))}")

def write_list(bank):
    out = ["# 題庫定稿清單", ""]
    for ans, name in [(True, "真題"), (False, "假題")]:
        rows = [q for q in bank if q["answer"] == ans]
        out += [f"## {name}（{len(rows)} 題）", "", "| 編號 | 敘述 | 分類 | 難度 | 解釋 | 來源 |", "| --- | --- | --- | --- | --- | --- |"]
        for q in rows:
            src = "、".join(f"[{x['label']}]({x['url']})" for x in q["sources"])
            out.append(f"| {q['id']} | {q['statement']} | {q['category']} | {q['difficulty']} | {q['explanation']} | {src} |")
        out.append("")
    open(ROOT / "questions/題庫定稿清單.md", "w", encoding="utf-8").write("\n".join(out))

if __name__ == "__main__":
    main()
