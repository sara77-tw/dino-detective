"""步驟 4：用 GPlates Web Service 的 PALEOMAP 模型，把每個產地換算成各張地圖年代的位置，
並檢查產地在自己所屬的地圖上是否落在陸地或淺海。

用法：python3 tools/globe/paleo_coords.py
需要：species_db 的產地已寫入 site；sources/paleodem/ 已有各年代的 PaleoDEM。
輸出：
- db/paleo_coords.json：由程式產生的古座標與古地形高度，不手改
- globe_work/deep_sea.md：在自己所屬地圖上高度低於門檻（深海）的產地，以及年代橫跨兩張地圖的產地
"""
import datetime

from common import (CONTENT, DB, GWS, WORK, era_ranges, get_json, load, load_dem, map_for_age,
                    map_species, sample_dem, save)

MODEL = "PALEOMAP"
SHALLOW_LIMIT_M = -200


def reconstruct(points, age):
    """points：[(lat, lng)]；回傳同順序的 [(lat, lng) 或 None]。"""
    if age == 0:
        return list(points)
    out = []
    for k in range(0, len(points), 100):
        chunk = points[k:k + 100]
        params = {"points": ",".join(f"{lng},{lat}" for lat, lng in chunk), "time": age,
                  "model": MODEL, "return_null_points": ""}
        res = get_json(f"{GWS}/reconstruct/reconstruct_points/", params)
        coords = res["coordinates"] if "coordinates" in res else [
            f["geometry"]["coordinates"] if f.get("geometry") else None for f in res["features"]]
        if len(coords) != len(chunk):
            raise RuntimeError(f"GPlates 回傳的點數（{len(coords)}）和送出的點數（{len(chunk)}）不同")
        out += [None if c is None else (c[1], c[0]) for c in coords]
    return out


def main():
    maps = load(CONTENT / "globe_maps.json")
    ranges = era_ranges()
    sites = []
    for rec in map_species():
        for i, loc in enumerate(rec["fossil_locations"]):
            s = loc.get("site")
            if not s:
                continue
            own, touched = map_for_age(s["age_mya"]["max"], s["age_mya"]["min"], maps, ranges)
            sites.append({"species": rec["id"], "name_zh": rec["name_zh"], "location_index": i,
                          "pbdb_collection": s["pbdb_collection"], "lat": s["lat"], "lng": s["lng"],
                          "own_map": own, "spans_maps": touched if len(touched) > 1 else [],
                          "paleo": {}, "elevation_m": {}})
    print(f"{len(sites)} 個產地，{len(maps)} 張地圖")
    pts = [(s["lat"], s["lng"]) for s in sites]
    for m in maps:
        print(f"換算 {m['label']}（{m['map_mya']} Ma）……")
        rec = reconstruct(pts, m["map_mya"])
        dem = load_dem(m["map_mya"])
        for s, p in zip(sites, rec):
            s["paleo"][m["id"]] = None if p is None else [round(p[0], 4), round(p[1], 4)]
            s["elevation_m"][m["id"]] = None if p is None else round(sample_dem(dem, *p))
    save(DB / "paleo_coords.json", {
        "model": MODEL,
        "service": "GPlates Web Service（https://gws.gplates.org）",
        "dem": "Scotese & Wright (2018) PALEOMAP PaleoDEMs，DOI 10.5281/zenodo.5460860",
        "generated": datetime.date.today().isoformat(),
        "maps": {m["id"]: m["map_mya"] for m in maps},
        "sites": sites,
    })

    md = ["# 古座標檢查", "", f"門檻：古地形高度低於 {SHALLOW_LIMIT_M} 公尺視為深海。", ""]
    deep = [s for s in sites if s["own_map"] and (s["elevation_m"][s["own_map"]] is None
                                                  or s["elevation_m"][s["own_map"]] < SHALLOW_LIMIT_M)]
    md += ["## 落在深海或無法換算的產地", ""]
    if deep:
        md += ["| 物種 | 產地 | PBDB | 所屬地圖 | 古座標 | 高度（公尺） |", "|---|---|---|---|---|---|"]
        for s in deep:
            md.append(f"| {s['name_zh']} | [{s['location_index']}] | {s['pbdb_collection']} | {s['own_map']} | "
                      f"{s['paleo'][s['own_map']]} | {s['elevation_m'][s['own_map']]} |")
    else:
        md.append("沒有。")
    md += ["", "## 年代橫跨兩張以上地圖的產地", "", "以年代範圍的中點決定所屬地圖。", ""]
    span = [s for s in sites if s["spans_maps"]]
    md += [f"- {s['name_zh']} [{s['location_index']}]（PBDB {s['pbdb_collection']}）：{'、'.join(s['spans_maps'])}，"
           f"歸入 {s['own_map']}" for s in span] or ["沒有。"]
    md += ["", "## 沒有所屬地圖的產地", ""]
    md += [f"- {s['name_zh']} [{s['location_index']}]" for s in sites if not s["own_map"]] or ["沒有。"]
    WORK.mkdir(exist_ok=True)
    (WORK / "deep_sea.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"完成：db/paleo_coords.json、globe_work/deep_sea.md（深海或無法換算 {len(deep)} 筆）")


if __name__ == "__main__":
    main()
