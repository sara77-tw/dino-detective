"""步驟 3a：從 PBDB 查出每一筆化石產地的候選採集點，產生核對清單。

用法：python3 tools/globe/pbdb_candidates.py
輸出：
- globe_work/pbdb_candidates.md：每筆產地前幾名候選採集點，給人核對
- globe_work/site_choices.json：選擇檔，在 collection_no 填入選定的採集點編號
  （已經填過的選擇會保留，不會被覆蓋）
"""
from common import (CC_ALIASES, PBDB, WORK, get_json, load, map_species, query_name, save)

TOP = 8
cache = {}


def collections(name, cc):
    key = (name, cc)
    if key not in cache:
        params = {"base_name": name, "cc": CC_ALIASES.get(cc, cc), "show": "loc,strat", "vocab": "pbdb"}
        cache[key] = get_json(f"{PBDB}/colls/list.json", params).get("records", [])
    return cache[key]


def score(c, hint):
    text_strat = " ".join(str(c.get(k) or "") for k in ("formation", "member", "stratgroup")).lower()
    text_place = " ".join(str(c.get(k) or "") for k in ("collection_name", "county", "state")).lower()
    s = 0
    if hint["states"]:
        if any(x.lower() in str(c.get("state") or "").lower() for x in hint["states"]):
            s += 4
        else:
            return None
    if any(x.lower() in text_strat for x in hint["formations"]):
        s += 3
    if any(x.lower() in text_place for x in hint["keywords"]):
        s += 2
    return s


def fmt(c):
    age = f"{c.get('early_interval', '')}"
    if c.get("late_interval") and c.get("late_interval") != c.get("early_interval"):
        age += f" – {c['late_interval']}"
    strat = c.get("formation") or ""
    if c.get("member"):
        strat += f"（{c['member']} Mbr）"
    place = "，".join(str(c[k]) for k in ("state", "county") if c.get(k))
    return (f"| {c['collection_no']} | {c.get('collection_name', '')} | {strat} | {place} | "
            f"{c.get('lat')}, {c.get('lng')} | {age}（{c.get('max_ma')}–{c.get('min_ma')} Ma） |")


def main():
    hints = load(WORK.parent / "tools/globe/place_hints.json")
    choices_path = WORK / "site_choices.json"
    old = {(x["species"], x["index"]): x for x in (load(choices_path) if choices_path.exists() else [])}
    md = ["# PBDB 候選採集點", "",
          "每筆產地依州、地層、地名關鍵字比對後排序。核對後在 `site_choices.json` 的 `collection_no` 填入選定的編號。", ""]
    choices = []
    for rec in map_species():
        name = query_name(rec)
        md += [f"## {rec['name_zh']}（PBDB 查詢名稱：{name}）", ""]
        for i, (loc, hint) in enumerate(zip(rec["fossil_locations"], hints[rec["id"]])):
            label = " ".join(x for x in (loc["country"], loc["region"], loc["formation"]) if x)
            print(f"{rec['id']} [{i}] {label}")
            ranked = []
            for c in collections(name, hint["cc"]):
                s = score(c, hint)
                if s is not None:
                    ranked.append((s, int(c.get("n_occs") or 0), c))
            ranked.sort(key=lambda x: (-x[0], -x[1]))
            md += [f"### [{i}] {label}", ""]
            if not ranked:
                md += ["PBDB 查無符合的採集點。", ""]
            else:
                md += [f"共 {len(ranked)} 個符合的採集點，列出前 {min(TOP, len(ranked))} 個。", "",
                       "| 編號 | 採集點名稱 | 地層 | 州、郡 | 現代緯度, 經度 | 年代 |",
                       "|---|---|---|---|---|---|"]
                md += [fmt(c) for _, _, c in ranked[:TOP]] + [""]
            prev = old.get((rec["id"], i), {})
            choices.append({
                "species": rec["id"], "index": i, "label": label,
                "collection_no": prev.get("collection_no"),
                "type_locality": prev.get("type_locality", False),
                "type_locality_src": prev.get("type_locality_src", []),
                "candidates": [c["collection_no"] for _, _, c in ranked[:TOP]],
            })
    WORK.mkdir(exist_ok=True)
    (WORK / "pbdb_candidates.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    save(choices_path, choices)
    print(f"完成：globe_work/pbdb_candidates.md、globe_work/site_choices.json（{len(choices)} 筆產地）")


if __name__ == "__main__":
    main()
