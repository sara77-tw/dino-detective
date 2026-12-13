"""檢查 eras_db.json 與 species_db.json 是否符合「資料庫格式規格」。

用法：python validate.py [資料夾]
  ERROR：違反規格，必須修正
  TODO ：內容尚未填寫（已在 checked_empty 標記為查過留空的欄位不列入）
  注意 ：不違反規格，但需要人工確認，例如產地年代和物種年代沒有重疊
  外型 appearance 中證據等級為 C 的項目，src 可以是空的
"""
import json, os, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
errors, todos, notes = [], [], []
def err(i, m): errors.append(f"[{i}] {m}")
def note(i, m): notes.append(f"[{i}] {m}")
def todo(i, m): todos.append(f"[{i}] {m}")

# ---------- 規格中的可用值 ----------
STAGES = {
 "寒武紀": ["紐芬蘭世", "第二世", "苗嶺世", "芙蓉世"],
 "奧陶紀": ["早期", "中期", "晚期"],
 "志留紀": ["蘭多維列世", "文洛克世", "羅德洛世", "普里道利世"],
 "泥盆紀": ["早期", "中期", "晚期"],
 "石炭紀": ["密西西比亞紀", "賓夕法尼亞亞紀"],
 "二疊紀": ["烏拉爾世", "瓜達魯普世", "樂平世"],
 "三疊紀": ["早期", "中期", "晚期"],
 "侏羅紀": ["早期", "中期", "晚期"],
 "白堊紀": ["早期", "晚期"],
 "古近紀": ["古新世", "始新世", "漸新世"],
 "新近紀": ["中新世", "上新世"],
 "第四紀": ["更新世", "全新世"],
}
ERA_TYPES = {"eon", "era", "period", "event"}
EVENT_KINDS = {"大滅絕", "里程碑"}
TAXON_RANKS = {"門", "綱", "亞綱", "總目", "目", "亞目", "科", "屬", "種"}
GROUPS = {"獸腳類", "蜥腳形類", "鳥臀類", "早期恐龍", "鳥翼類", "鳥類", "翼龍類", "鱷類", "有鱗類",
          "海生爬行動物", "合弓類", "哺乳類", "軟骨魚類", "肉鰭魚類", "節肢動物", "昆蟲", "頭足類",
          "蕨類植物", "裸子植物", "放射齒類", "葉足動物", "早期脊索動物", "盾皮魚類"}
SECTIONS = {"古生代", "三疊紀", "侏羅紀", "白堊紀", "大滅絕之後"}
DIETS = {"肉食", "植食", "雜食", "魚食", "濾食", "吸血", "光合作用"}
HABITATS = {"陸生", "海生", "淡水", "飛行"}
RELATIONS = {"前輩", "同時代", "近親", "後代", "常被誤認", "恐龍之後"}
PARTS = ["整體比例與姿態", "頭部", "口部與牙齒", "眼睛", "頸部", "軀幹", "前肢", "後肢與腳", "尾巴",
         "翅膀或鰭", "殼或外骨骼", "特殊構造", "體表", "顏色", "環境"]
PARTS_REQUIRED = ["整體比例與姿態", "體表", "顏色", "環境"]
LEVELS = {"A", "B", "C"}

ERA_KEYS = ["id", "type", "name_zh", "name_en", "parent", "time_range", "stages", "environment",
            "event_kind", "causes", "evidence", "effects", "representative_species", "key_events",
            "myths", "fun_facts", "sources"]
SITE_KEYS = ["pbdb_collection", "name", "lat", "lng", "age_mya", "interval", "type_locality", "src"]
SPECIES_KEYS = ["id", "name_zh", "name_zh_alt", "name_sci", "taxon_rank", "taxonomy", "is_dinosaur",
                "not_dinosaur_note", "period", "time_range", "size", "diet", "habitat",
                "fossil_locations", "myths", "fun_facts", "features", "link_to_dinosaurs", "usage",
                "sources"]
ENV_KEYS = ["climate", "geography", "sea_level", "plants"]

# ---------- 共用檢查 ----------
def check_sources(i, rec):
    ids = set()
    for s in rec.get("sources", []):
        for k in ["id", "title", "url", "license", "accessed"]:
            if not s.get(k):
                err(i, f"來源 {s.get('id')} 缺少 {k}")
        if s.get("id") in ids:
            err(i, f"來源 id 重複：{s.get('id')}")
        ids.add(s.get("id"))
    def walk(o, path):
        if isinstance(o, dict):
            if "src" in o:
                if not o["src"] and not (path.startswith("appearance") and o.get("level") == "C"):
                    err(i, f"{path} 的 src 是空的")
                for x in o["src"]:
                    if x not in ids:
                        err(i, f"{path} 引用不存在的來源 {x}")
            for k, v in o.items():
                if k not in ("sources", "checked_empty"):
                    walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for n, v in enumerate(o):
                walk(v, f"{path}[{n}]")
    walk(rec, "")

def check_range(i, r, label):
    if r is None:
        return
    if r["start_mya"] < r["end_mya"]:
        err(i, f"{label} 起點晚於迄點")

def check_minmax(i, r, label):
    if r is None:
        return
    if r["min"] > r["max"]:
        err(i, f"{label} 的 min 大於 max")

def get_path(rec, path):
    o = rec
    for p in path.split("."):
        if isinstance(o, list) and p.isdigit() and int(p) < len(o):
            o = o[int(p)]
        elif isinstance(o, dict) and p in o:
            o = o[p]
        else:
            return KeyError
    return o

def is_empty(v):
    return v is None or v == [] or v == {}

def content_check(i, rec, paths):
    """列出尚未填寫的內容欄位；checked_empty 中的欄位視為已查過留空。"""
    ce = rec.get("checked_empty", {})
    if not isinstance(ce, dict):
        err(i, "checked_empty 必須是物件（欄位路徑: 原因）")
        ce = {}
    for p, reason in ce.items():
        v = get_path(rec, p)
        if v is KeyError and p.endswith(".site") and get_path(rec, p[:-5]) is not KeyError:
            v = None
        if v is KeyError:
            err(i, f"checked_empty 標記的欄位不存在：{p}")
        elif not is_empty(v):
            err(i, f"checked_empty 標記 {p} 為留空，但該欄位有內容")
        if not reason:
            err(i, f"checked_empty 的 {p} 沒有寫原因")
    for p in paths:
        if p in ce:
            continue
        v = get_path(rec, p)
        if v is not KeyError and is_empty(v):
            todo(i, f"{p} 尚未填寫")

# ---------- 年代資料庫 ----------
eras = json.load(open(os.path.join(ROOT, "eras_db.json"), encoding="utf-8"))
era_by = {}
for r in eras:
    i = r.get("id", "?")
    for k in ERA_KEYS:
        if k not in r:
            err(i, f"缺少欄位 {k}")
    if i in era_by:
        err(i, "id 重複")
    era_by[i] = r
    if r.get("type") not in ERA_TYPES:
        err(i, f"type 不合法：{r.get('type')}")
    check_sources(i, r)
    check_range(i, r["time_range"], "time_range")
    t = r["type"]
    if t == "period":
        names = [s["name"] for s in r["stages"]]
        if names != STAGES.get(r["name_zh"]):
            err(i, f"分期與規格第 4.4 節不符：{names}")
        if r["stages"]:
            if r["stages"][0]["start_mya"] != r["time_range"]["start_mya"]:
                err(i, "第一個分期起點不等於紀的起點")
            if r["stages"][-1]["end_mya"] != r["time_range"]["end_mya"]:
                err(i, "最後一個分期迄點不等於紀的迄點")
            for a, b in zip(r["stages"], r["stages"][1:]):
                if a["end_mya"] != b["start_mya"]:
                    err(i, f"分期 {a['name']} 與 {b['name']} 不相接")
            for s in r["stages"]:
                check_range(i, s, f"分期 {s['name']}")
    elif r["stages"]:
        err(i, "只有 period 可以有 stages")

    if t == "event":
        if r["event_kind"] not in EVENT_KINDS:
            err(i, "事件的 event_kind 必須是 大滅絕 或 里程碑")
        if r["environment"] is not None:
            err(i, "事件的 environment 必須是 null")
        paths = ["key_events"]
        if r["event_kind"] == "大滅絕":
            paths = ["causes", "evidence", "effects", "myths.signature", "fun_facts"]
        content_check(i, r, paths)
    else:
        if r["event_kind"] is not None:
            err(i, "非事件的 event_kind 必須是 null")
        for k in ["causes", "evidence", "effects"]:
            if r[k]:
                err(i, f"非大滅絕事件的 {k} 必須是 []")
        env = r["environment"] or {}
        for k in ENV_KEYS:
            if k not in env:
                err(i, f"environment 缺少 {k}")
        paths = [f"environment.{k}" for k in ENV_KEYS] + ["key_events", "myths.signature", "fun_facts"]
        if t == "period":
            paths.append("representative_species")
        content_check(i, r, paths)

for i, r in era_by.items():
    p = r.get("parent")
    if p is None:
        continue
    if p not in era_by:
        err(i, f"parent {p} 不存在")
        continue
    pr, cr = era_by[p]["time_range"], r["time_range"]
    if not (pr["start_mya"] >= cr["start_mya"] and cr["end_mya"] >= pr["end_mya"]):
        err(i, f"年代超出上一層 {p} 的範圍")

for t in ["eon", "era", "period"]:
    xs = sorted([r for r in eras if r["type"] == t], key=lambda r: -r["time_range"]["start_mya"])
    for a, b in zip(xs, xs[1:]):
        if a["time_range"]["end_mya"] != b["time_range"]["start_mya"]:
            err(a["id"], f"與下一個 {t}（{b['id']}）不相接")

periods = {r["name_zh"]: r for r in eras if r["type"] == "period"}

def unit_range(period_name, stage):
    """回傳某紀（或某分期）的 (起, 迄, 起點誤差, 迄點誤差)。"""
    p = periods[period_name]
    if stage is None:
        tr = p["time_range"]
    else:
        tr = next(s for s in p["stages"] if s["name"] == stage)
    return (tr["start_mya"], tr["end_mya"],
            tr.get("start_uncertainty", 0), tr.get("end_uncertainty", 0))

def overlap(a0, a1, b0, b1):
    """兩段年代（起 >= 迄）是否重疊。"""
    return a0 >= b1 and b0 >= a1

# ---------- 生物資料庫 ----------
sp_path = os.path.join(ROOT, "species_db.json")
species = json.load(open(sp_path, encoding="utf-8")) if os.path.exists(sp_path) else []
sp_by = {}
dino_start = era_by.get("dinosaurs_appear", {}).get("time_range", {}).get("start_mya")
kpg = era_by.get("end_cretaceous_extinction", {}).get("time_range", {}).get("start_mya")

sites_all = []
for r in species:
    i = r.get("id", "?")
    missing = [k for k in SPECIES_KEYS if k not in r]
    for k in missing:
        err(i, f"缺少欄位 {k}")
    if missing:
        continue
    if i in sp_by:
        err(i, "id 重複")
    sp_by[i] = r
    check_sources(i, r)

    if r["taxon_rank"] not in TAXON_RANKS:
        err(i, f"taxon_rank 不合法：{r['taxon_rank']}")
    if r["taxonomy"].get("group") not in GROUPS:
        err(i, f"taxonomy.group 不合法：{r['taxonomy'].get('group')}")
    if not r["taxonomy"].get("lineage"):
        err(i, "taxonomy.lineage 不可為空")

    if r["is_dinosaur"]:
        if r["not_dinosaur_note"] is not None:
            err(i, "is_dinosaur 為 true 時 not_dinosaur_note 必須是 null")
    else:
        if not r["not_dinosaur_note"]:
            err(i, "is_dinosaur 為 false 時必須填 not_dinosaur_note")
        if r["link_to_dinosaurs"] is None:
            err(i, "恐龍以外的生物必須填 link_to_dinosaurs")
    link = r["link_to_dinosaurs"]
    if link is not None and link.get("relation") not in RELATIONS:
        err(i, f"link_to_dinosaurs.relation 不合法：{link.get('relation')}")

    # 年代與分期
    tr = r["time_range"]
    check_range(i, tr, "time_range")
    pe = r["period"]
    for end in ["start", "end"]:
        x = pe[end]
        if x["period"] == "現存":
            if end == "start":
                err(i, "period.start 不可為 現存")
            elif tr["end_mya"] != 0:
                err(i, "現存生物的 time_range.end_mya 必須是 0")
            if x["stage"] is not None:
                err(i, "period.end 為 現存 時 stage 必須是 null")
            continue
        if x["period"] not in periods:
            err(i, f"period.{end} 的紀不存在：{x['period']}")
            continue
        if x["stage"] is not None and x["stage"] not in STAGES[x["period"]]:
            err(i, f"period.{end} 的分期不存在：{x['period']} {x['stage']}")
            continue
        u0, u1, e0, e1 = unit_range(x["period"], x["stage"])
        v = tr[f"{end}_mya"]
        if not (u0 + e0 >= v >= u1 - e1):
            label = x["period"] + (x["stage"] or "")
            err(i, f"time_range.{end}_mya（{v}）不在 {label} 的範圍內（{u0}–{u1}）")

    # 時間線與用途
    us = r["usage"]
    for k in ["timeline", "timeline_marker", "comparator", "quiz"]:
        if not isinstance(us.get(k), bool):
            err(i, f"usage.{k} 必須是 true 或 false")
    if us.get("timeline") and us.get("timeline_marker"):
        err(i, "usage.timeline 與 usage.timeline_marker 不可同時為 true")
    sec = pe.get("timeline_section")
    if us.get("timeline") or us.get("timeline_marker"):
        if sec not in SECTIONS:
            err(i, f"period.timeline_section 不合法：{sec}")
    elif sec is not None:
        err(i, "不在時間線上的生物，timeline_section 必須是 null")

    # 尺寸、食性、生存型態
    sz = r["size"]
    for k in ["length_m", "hip_height_m", "height_m", "weight_kg"]:
        if k not in sz:
            err(i, f"size 缺少欄位 {k}")
        check_minmax(i, sz.get(k), f"size.{k}")
    for m in sz.get("other_measurements", []):
        check_minmax(i, m, f"size.other_measurements（{m.get('label')}）")
    for d in r["diet"]["types"]:
        if d not in DIETS:
            err(i, f"diet.types 不合法：{d}")
    for h in r["habitat"]["types"]:
        if h not in HABITATS:
            err(i, f"habitat.types 不合法：{h}")
    ce = r.get("checked_empty", {}) if isinstance(r.get("checked_empty"), dict) else {}
    for n, loc in enumerate(r["fossil_locations"]):
        if not loc.get("country"):
            err(i, "fossil_locations 每一筆都必須有 country")
        # 恐龍地圖的產地座標（規格第 3.6 節）
        site = loc.get("site")
        label = f"fossil_locations[{n}].site"
        if site is None:
            if us.get("timeline") and f"fossil_locations.{n}.site" not in ce:
                todo(i, f"{label} 尚未填寫")
            continue
        missing = [k for k in SITE_KEYS if k not in site]
        if missing:
            err(i, f"{label} 缺少欄位 {'、'.join(missing)}")
            continue
        if not isinstance(site["pbdb_collection"], int):
            err(i, f"{label}.pbdb_collection 必須是整數")
        if not isinstance(site["lat"], (int, float)) or not -90 <= site["lat"] <= 90:
            err(i, f"{label}.lat 必須介於 -90 與 90")
        if not isinstance(site["lng"], (int, float)) or not -180 <= site["lng"] <= 180:
            err(i, f"{label}.lng 必須介於 -180 與 180")
        if not isinstance(site["type_locality"], bool):
            err(i, f"{label}.type_locality 必須是 true 或 false")
        age = site["age_mya"]
        check_minmax(i, age, f"{label}.age_mya")
        if not overlap(age["max"], age["min"], tr["start_mya"] + tr.get("start_uncertainty", 0),
                       tr["end_mya"] - tr.get("end_uncertainty", 0)):
            note(i, f"{label} 的年代（{age['max']}–{age['min']}）和該生物的 time_range"
                    f"（{tr['start_mya']}–{tr['end_mya']}）沒有重疊，請確認兩者的來源")
        sites_all.append((i, n, site))

    # 外型（規格第 3.5 節）：時間線卡片生物必填
    ap = r.get("appearance")
    if ap is not None:
        if not isinstance(ap, list):
            err(i, "appearance 必須是陣列")
            ap = []
        for n, x in enumerate(ap):
            if x.get("part") not in PARTS:
                err(i, f"appearance[{n}] 的 part 不合法：{x.get('part')}")
            if x.get("level") not in LEVELS:
                err(i, f"appearance[{n}] 的 level 不合法：{x.get('level')}")
            if not x.get("text"):
                err(i, f"appearance[{n}] 沒有 text")
        if ap:
            missing = [p for p in PARTS_REQUIRED if p not in {x.get("part") for x in ap}]
            if missing:
                err(i, f"appearance 缺少必要部位：{'、'.join(missing)}")
    if r["usage"].get("timeline") and not ap and "appearance" not in r.get("checked_empty", {}):
        todo(i, "appearance 尚未填寫")

    # 關係與年代一致（規格第 6 節第 11 條）
    if link is not None and dino_start is not None and kpg is not None:
        rel = link.get("relation")
        if rel == "同時代" and not overlap(tr["start_mya"], tr["end_mya"], dino_start, kpg):
            err(i, "relation 為 同時代，但年代和恐龍存在的期間沒有重疊")
        if rel == "前輩" and not tr["end_mya"] > dino_start:
            err(i, "relation 為 前輩，但 end_mya 沒有早於恐龍出現")
        if rel == "恐龍之後" and not tr["start_mya"] < kpg:
            err(i, "relation 為 恐龍之後，但 start_mya 沒有晚於白堊紀末大滅絕")
        if rel == "常被誤認" and not tr["start_mya"] < kpg:
            err(i, "relation 為 常被誤認，但 start_mya 沒有晚於白堊紀末大滅絕")

    content_check(i, r, ["size.length_m", "size.hip_height_m", "size.height_m", "size.weight_kg", "fossil_locations", "myths.signature",
                         "fun_facts", "features"])

# 古座標檔（規格第 7 節）：必須和資料庫中的產地一致
pc_path = os.path.join(ROOT, "paleo_coords.json")
if os.path.exists(pc_path):
    pc = json.load(open(pc_path, encoding="utf-8"))
    have = {(s["species"], s["location_index"]): s for s in pc.get("sites", [])}
    for i, n, site in sites_all:
        s = have.pop((i, n), None)
        if s is None:
            err(i, f"fossil_locations[{n}] 不在 paleo_coords.json 中，請重跑 tools/globe/paleo_coords.py")
        elif (s["pbdb_collection"], s["lat"], s["lng"]) != (site["pbdb_collection"], site["lat"], site["lng"]):
            err(i, f"fossil_locations[{n}] 的座標和 paleo_coords.json 不一致，請重跑 tools/globe/paleo_coords.py")
    for (i, n) in have:
        err(i, f"paleo_coords.json 有 fossil_locations[{n}]，但資料庫中沒有這個產地座標，請重跑 tools/globe/paleo_coords.py")

# 代表生物（規格第 6 節第 10 條）：必須存在於生物資料庫，且年代和該紀重疊
for r in eras:
    for sid in r["representative_species"]:
        if not species:
            err(r["id"], f"representative_species 引用 {sid}，但生物資料庫尚未建立")
            continue
        if sid not in sp_by:
            err(r["id"], f"representative_species 中的 {sid} 不存在於生物資料庫")
            continue
        a, b = sp_by[sid]["time_range"], r["time_range"]
        if not overlap(a["start_mya"], a["end_mya"], b["start_mya"], b["end_mya"]):
            err(r["id"], f"代表生物 {sid} 的年代和 {r['name_zh']} 沒有重疊")

print(f"年代資料庫 {len(eras)} 筆、生物資料庫 {len(species)} 筆")
print(f"ERROR {len(errors)} 項")
for e in errors:
    print("  ERROR", e)
print(f"注意 {len(notes)} 項")
for n in notes:
    print("  注意 ", n)
print(f"TODO {len(todos)} 項")
for t in todos:
    print("  TODO ", t)
sys.exit(1 if errors else 0)
