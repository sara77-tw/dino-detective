"""把 db/ 的兩份主資料轉成網站使用的資料檔，輸出到 web_data/。

用法：python tools/convert.py
需要的檔案：db/species_db.json、db/eras_db.json
選用的檔案：
- ai_outputs/intros.json（{species_id: 介紹文字}，AI 生成並經人工檢查）
- content/era_notes.json（時代與大滅絕介紹，人工確認的固定內容，原樣複製）
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "db"
OUT = ROOT / "web_data"
AI = ROOT / "ai_outputs"
CONTENT = ROOT / "content"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def num(x):
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    if "." in s:
        a, b = s.split(".")
    else:
        a, b = s, ""
    a = f"{int(a):,}"
    return a + ("." + b if b else "")


def fmt_range(r, units):
    """units：由小到大的 (門檻, 倍率, 單位)，門檻以原單位計。"""
    if not r:
        return None
    lo, hi = r["min"], r["max"]
    for limit, mul, unit in units:
        if hi < limit:
            break
    a, b = num(lo * mul), num(hi * mul)
    return f"約 {a} {unit}" if lo == hi else f"{a}–{b} {unit}"


LEN = [(0.01, 1000, "毫米"), (1, 100, "公分"), (float("inf"), 1, "公尺")]
MASS = [(1, 1000, "公克"), (1000, 1, "公斤"), (float("inf"), 0.001, "公噸")]


def src_list(rec):
    return [{"title": s["title"], "url": s["url"]} for s in rec["sources"]]


def convert_species(species, intros):
    out = []
    for r in species:
        u = r["usage"]
        map_only = not any(u.values())   # 地圖限定物種：只在恐龍地圖的資訊卡片使用
        if not (u["timeline"] or u["timeline_marker"] or map_only):
            continue
        t = r["time_range"]
        base = {
            "id": r["id"],
            "name_zh": r["name_zh"],
            "name_sci": r["name_sci"],
            "era_section": r["period"]["timeline_section"],
            "group": r["taxonomy"]["group"],
            "is_dinosaur": r["is_dinosaur"],
            "start_mya": t["start_mya"],
            "end_mya": t["end_mya"],
            "start_approx": t.get("start_approx", False),
            "end_approx": t.get("end_approx", False),
        }
        if u["timeline_marker"]:
            base.update({"display": "marker", "in_comparator": False})
            out.append(base)
            continue
        sz = r["size"]
        countries = []
        for loc in r["fossil_locations"]:
            if loc["country"] not in countries:
                countries.append(loc["country"])
        base.update({
            "length": fmt_range(sz["length_m"], LEN),
            "hip_height": fmt_range(sz["hip_height_m"], LEN),
            "height": fmt_range(sz["height_m"], LEN),
            "weight": fmt_range(sz["weight_kg"], MASS),
            "other_sizes": [{"label": m["label"], "value": fmt_range(m, LEN)} for m in sz["other_measurements"]],
            "diet": "、".join(r["diet"]["types"]),
            "fossil_location": "、".join(countries) or None,
            "intro": intros.get(r["id"], "內容整理中"),
            "fun_fact": r["fun_facts"][0]["text"] if r["fun_facts"] else None,
            "image": None if map_only else f"assets/images/species_{r['id']}.webp",
            "sources": src_list(r),
            "in_comparator": u["comparator"],
        })
        if map_only:
            base["display"] = "map"
        out.append(base)
    out.sort(key=lambda x: -x["start_mya"])
    return out


def src_of(x):
    return list(x.get("src") or []) if isinstance(x, dict) else []


def doc_lines_species(r):
    """回傳 [(一行文字, 來源 id 清單)]；第一行是名稱，沒有來源。"""
    lines = [(f"{r['name_zh']}（{r['name_sci']}）", [])]
    if r["not_dinosaur_note"]:
        lines.append((r["not_dinosaur_note"] + "。", []))
    t = r["time_range"]
    end = "現在" if t["end_mya"] == 0 else f" {num(t['end_mya'])} 百萬年前"
    lines.append((f"生存年代：{num(t['start_mya'])} 百萬年前至{end}。", src_of(t)))
    sz = r["size"]
    for label, key, units in [("體長", "length_m", LEN), ("臀高", "hip_height_m", LEN),
                              ("身高", "height_m", LEN), ("體重", "weight_kg", MASS)]:
        v = fmt_range(sz[key], units)
        if v:
            lines.append((f"{label}：{v}。", src_of(sz[key])))
    for m in sz["other_measurements"]:
        lines.append((f"{m['label']}：{fmt_range(m, LEN)}。", src_of(m)))
    d = r["diet"]
    lines.append((f"食性：{'、'.join(d['types'])}" + (f"，{d['detail']}" if d["detail"] else "") + "。", src_of(d)))
    h = r["habitat"]
    if h["detail"]:
        lines.append((f"棲地：{h['detail']}。", src_of(h)))
    locs = ["".join(x for x in [l["country"], l["region"], l["formation"]] if x) for l in r["fossil_locations"]]
    if locs:
        ids = []
        for l in r["fossil_locations"]:
            ids += [i for i in src_of(l) if i not in ids]
        lines.append(("化石發現地：" + "、".join(locs) + "。", ids))
    for f in r["features"]:
        lines.append((f"{f['name']}：{f['text']}。", src_of(f)))
    for f in r["fun_facts"]:
        lines.append((f["text"] + "。", src_of(f)))
    myths = ([r["myths"]["signature"]] if r["myths"]["signature"] else []) + r["myths"]["others"]
    for m in myths:
        lines.append((f"常見的錯誤說法是「{m['myth']}」；事實上，{m['fact']}。", src_of(m)))
    link = r["link_to_dinosaurs"]
    if link:
        lines.append((link["text"] + "。", src_of(link)))
    return lines


def doc_lines_era(e):
    t = e["time_range"]
    if t["start_mya"] == t["end_mya"]:
        when = f"約 {num(t['start_mya'])} 百萬年前"
    else:
        end = "現在" if t["end_mya"] == 0 else f" {num(t['end_mya'])} 百萬年前"
        when = f"{num(t['start_mya'])} 百萬年前至{end}"
    lines = [(f"{e['name_zh']}（{e['name_en']}）", []), (f"年代：{when}。", src_of(t))]
    env = e["environment"] or {}
    for label, key in [("氣候", "climate"), ("地理", "geography"), ("海平面", "sea_level"), ("植物", "plants")]:
        if env.get(key):
            lines.append((f"{label}：{env[key]['text']}。", src_of(env[key])))
    for group, label in [("causes", "原因"), ("evidence", "證據"), ("effects", "影響"), ("key_events", "")]:
        for x in e[group]:
            lines.append(((f"{label}－" if label else "") + f"{x['name']}：{x['text']}。", src_of(x)))
    for f in e["fun_facts"]:
        lines.append((f["text"] + "。", src_of(f)))
    myths = ([e["myths"]["signature"]] if e["myths"]["signature"] else []) + e["myths"]["others"]
    for m in myths:
        lines.append((f"常見的錯誤說法是「{m['myth']}」；事實上，{m['fact']}。", src_of(m)))
    return lines


def make_doc(rec, lines):
    by_id = {s["id"]: {"title": s["title"], "url": s["url"]} for s in rec["sources"]}
    return {
        "id": f"doc_{rec['id']}",
        "title": rec["name_zh"],
        "content": "\n".join(text for text, _ in lines),
        "lines": [{"text": text, "sources": [by_id[i] for i in ids if i in by_id]} for text, ids in lines],
        "source": src_list(rec)[0],
        "sources": src_list(rec),
    }


def convert_docs(species, eras):
    return ([make_doc(r, doc_lines_species(r)) for r in species if any(r["usage"].values())] +
            [make_doc(e, doc_lines_era(e)) for e in eras])


OVERVIEW = ["earth_formation", "cambrian_explosion", "end_permian_extinction",
            "dinosaurs_appear", "end_cretaceous_extinction", "humans_appear"]


def convert_overview(eras):
    by_id = {e["id"]: e for e in eras}
    return [{"mya": by_id[i]["time_range"]["start_mya"], "label": by_id[i]["name_zh"]} for i in OVERVIEW]


def convert_globe(species):
    """恐龍地圖：地圖設定與各產地的古座標（古座標由 tools/globe/paleo_coords.py 產生）。"""
    pc_path = DB / "paleo_coords.json"
    if not pc_path.exists():
        return None
    maps = load(CONTENT / "globe_maps.json")
    by_id = {r["id"]: r for r in species}
    sites = []
    for s in load(pc_path)["sites"]:
        rec = by_id[s["species"]]
        loc = rec["fossil_locations"][s["location_index"]]
        site = loc["site"]
        src = next(x for x in rec["sources"] if x["id"] == site["src"][0])
        sites.append({
            "species": s["species"],
            "location": " ".join(x for x in (loc["country"], loc["region"], loc["formation"]) if x),
            "site_name": site["name"],
            "interval": site["interval"],
            "age_mya": site["age_mya"],
            "type_locality": site["type_locality"],
            "own_map": s["own_map"],
            "paleo": s["paleo"],
            "source": {"title": src["title"], "url": src["url"]},
        })
    lab_path = CONTENT / "continent_label_coords.json"
    labels = load(lab_path)["maps"] if lab_path.exists() else {}
    return {
        "maps": [{"id": m["id"], "label": m["label"], "map_mya": m["map_mya"],
                  "continents": m.get("continents"), "texture": f"assets/globe/{m['id']}",
                  "labels": [{"name": x["name"], "p": x["paleo"]} for x in labels.get(m["id"], [])]}
                 for m in maps],
        "sites": sites,
    }


def main():
    species = load(DB / "species_db.json")
    eras = load(DB / "eras_db.json")
    intros = load(AI / "intros.json") if (AI / "intros.json").exists() else {}
    OUT.mkdir(exist_ok=True)
    outputs = {
        "species.json": convert_species(species, intros),
        "live_docs.json": convert_docs(species, eras),
        "overview.json": convert_overview(eras),
    }
    globe = convert_globe(species)
    if globe:
        outputs["globe.json"] = globe
    if (CONTENT / "era_notes.json").exists():
        outputs["era_notes.json"] = load(CONTENT / "era_notes.json")
    for name, data in outputs.items():
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        n = len(data["sites"]) if name == "globe.json" else len(data)
        print(f"{name:18s} {n:4d} 筆")


if __name__ == "__main__":
    main()
