"""彙整兩份主資料中的所有來源，依網址去除重複。

輸出：
- web_data/sources_all.json：網站「資料來源與授權」使用，每筆含名稱、網址、授權與引用它的條目
- docs/全部來源.md：人工檢查用的表格

用法：python tools/collect_sources.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "db"


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    merged = {}
    for fname in ["species_db.json", "eras_db.json"]:
        for rec in load(DB / fname):
            for s in rec["sources"]:
                item = merged.setdefault(s["url"], {"name": s["title"], "url": s["url"],
                                                    "license": s["license"], "used_by": []})
                if s["title"] != item["name"]:
                    item["name"] = item["name"].split("（")[0]
                if rec["name_zh"] not in item["used_by"]:
                    item["used_by"].append(rec["name_zh"])
    items = sorted(merged.values(), key=lambda x: x["name"].lower())

    (ROOT / "web_data").mkdir(exist_ok=True)
    (ROOT / "web_data" / "sources_all.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = ["# 恐龍偵探！：全部來源", "",
            f"共 {len(items)} 筆，依名稱排序。", "",
            "| 來源 | 授權 | 引用的條目 |", "|---|---|---|"]
    for it in items:
        name = it["name"].replace("|", "｜")
        rows.append(f"| [{name}]({it['url']}) | {it['license']} | {'、'.join(it['used_by'])} |")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "全部來源.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"來源 {len(items)} 筆")


if __name__ == "__main__":
    main()
