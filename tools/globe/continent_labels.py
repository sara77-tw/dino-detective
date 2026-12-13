"""陸塊名稱的位置：把 content/continent_labels.json 中每個名稱的現代錨點，
用與化石產地相同的 GPlates PALEOMAP 模型換算到各張地圖的年代。

用法：python3 tools/globe/continent_labels.py
輸出：
- content/continent_label_coords.json：由程式產生，不手改
- 錨點換算後落在深海（低於 -200 公尺）時改用備用錨點；全部落在深海或無法換算的名稱會列在終端機，請改錨點後重跑
"""
import datetime

from common import CONTENT, load, load_dem, sample_dem, save
from paleo_coords import MODEL, SHALLOW_LIMIT_M, reconstruct


def main():
    maps = {m["id"]: m for m in load(CONTENT / "globe_maps.json")}
    labels = load(CONTENT / "continent_labels.json")
    out, warn = {}, []
    for mid, items in labels.items():
        m = maps[mid]
        print(f"換算 {m['label']}（{m['map_mya']} Ma）……")
        # 每個名稱可以有備用錨點（alternates），依序取第一個落在陸地或淺海的
        cands = [[x["anchor"]] + x.get("alternates", []) for x in items]
        flat = [tuple(a) for c in cands for a in c]
        rec = iter(reconstruct(flat, m["map_mya"]))
        dem = load_dem(m["map_mya"])
        out[mid] = []
        for x, c in zip(items, cands):
            tried = []
            for a in c:
                p = next(rec)
                z = None if p is None else round(sample_dem(dem, *p))
                tried.append((a, p, z))
            ok = [t for t in tried if t[2] is not None and t[2] >= SHALLOW_LIMIT_M]
            a, p, z = ok[0] if ok else next((t for t in tried if t[1] is not None), (c[0], None, None))
            if p is None:
                warn.append(f"{m['label']}：{x['name']} 無法換算")
                continue
            if not ok:
                warn.append(f"{m['label']}：{x['name']} 的錨點都落在深海（使用 {list(a)}，{z} 公尺）")
            out[mid].append({"name": x["name"], "anchor": list(a), "paleo": [round(p[0], 4), round(p[1], 4)],
                             "elevation_m": z})
    save(CONTENT / "continent_label_coords.json", {
        "model": MODEL, "service": "GPlates Web Service（https://gws.gplates.org）",
        "generated": datetime.date.today().isoformat(), "maps": out})
    print("完成：content/continent_label_coords.json")
    for w in warn:
        print("注意：" + w)


if __name__ == "__main__":
    main()
