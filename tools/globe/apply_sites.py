"""步驟 3b：把 site_choices.json 中選定的 PBDB 採集點寫入 species_db.json。

用法：
  python3 tools/globe/apply_sites.py           只列出將寫入的內容，不修改資料庫
  python3 tools/globe/apply_sites.py --write   確認無誤後寫入

寫入的數字（座標、年代）原樣取自 PBDB，不做任何計算。
type_locality 為 true 時，type_locality_src 必須列出該物種 sources 中支持「模式標本產地」的來源 id。
"""
import datetime
import sys

from common import DB, PBDB, WORK, get_json, load, save

URL = "https://paleobiodb.org/classic/basicCollectionSearch?collection_no={}"


def main(write):
    species = load(DB / "species_db.json")
    by_id = {r["id"]: r for r in species}
    today = datetime.date.today().isoformat()
    rows, problems = [], []
    for ch in load(WORK / "site_choices.json"):
        no = ch.get("collection_no")
        if not no:
            continue
        rec = by_id[ch["species"]]
        loc = rec["fossil_locations"][ch["index"]]
        c = get_json(f"{PBDB}/colls/single.json", {"id": no, "show": "loc,strat", "vocab": "pbdb"})["records"][0]
        src_ids = {s["id"] for s in rec["sources"]}
        tl_src = ch.get("type_locality_src") or []
        if ch.get("type_locality") and not tl_src:
            problems.append(f"{rec['id']} [{ch['index']}] type_locality 為 true，但沒有 type_locality_src")
        for s in tl_src:
            if s not in src_ids:
                problems.append(f"{rec['id']} [{ch['index']}] type_locality_src 的 {s} 不在該物種的 sources 中")
        interval = c.get("early_interval", "")
        if c.get("late_interval") and c["late_interval"] != interval:
            interval += f" – {c['late_interval']}"
        rows.append((rec, loc, c, interval, ch))
        print(f"{rec['name_zh']} [{ch['index']}] {ch['label']}\n"
              f"    PBDB {no}：{c.get('collection_name')}｜{c.get('formation') or '-'}｜"
              f"{c.get('state') or '-'}\n"
              f"    緯度 {c['lat']}，經度 {c['lng']}｜{interval}（{c['max_ma']}–{c['min_ma']} Ma）"
              f"{'｜模式標本產地' if ch.get('type_locality') else ''}")
    if problems:
        print("\n必須先修正：")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    if not write:
        print(f"\n共 {len(rows)} 筆。確認無誤後加上 --write 寫入。")
        return
    for rec, loc, c, interval, ch in rows:
        url = URL.format(c["collection_no"])
        src = next((s for s in rec["sources"] if s["url"] == url), None)
        if src is None:
            n = 1
            while f"s{n}" in {s["id"] for s in rec["sources"]}:
                n += 1
            src = {"id": f"s{n}", "title": f"Paleobiology Database 採集點 {c['collection_no']}：{c.get('collection_name')}",
                   "url": url, "license": "CC BY 4.0", "accessed": today}
            rec["sources"].append(src)
        loc["site"] = {
            "pbdb_collection": int(c["collection_no"]),
            "name": c.get("collection_name"),
            "lat": float(c["lat"]),
            "lng": float(c["lng"]),
            "age_mya": {"min": float(c["min_ma"]), "max": float(c["max_ma"])},
            "interval": interval,
            "type_locality": bool(ch.get("type_locality")),
            "src": [src["id"]] + [s for s in ch.get("type_locality_src") or [] if s != src["id"]],
        }
    save(DB / "species_db.json", species)
    print(f"\n已寫入 {len(rows)} 筆。接著執行 cd db && python3 validate.py")


if __name__ == "__main__":
    main("--write" in sys.argv)
