"""步驟 1：下載 Scotese & Wright (2018) PALEOMAP PaleoDEMs（CC BY 4.0，DOI 10.5281/zenodo.5460860）。

用法：
  python3 tools/globe/download_paleodem.py              列出 Zenodo 上的檔案與大小
  python3 tools/globe/download_paleodem.py 檔名          下載指定檔案到 sources/paleodem/，若是 zip 則解壓縮
  python3 tools/globe/download_paleodem.py --check       檢查需要的年代是否都已備齊
"""
import sys
import urllib.request
import zipfile

from common import CONTENT, DEM_DIR, find_dem, get_json, load

RECORD = "https://zenodo.org/api/records/5460860"


def main(args):
    if args and args[0] == "--check":
        ok = True
        for m in load(CONTENT / "globe_maps.json"):
            try:
                print(f"{m['label']}（{m['map_mya']} Ma）：{find_dem(m['map_mya']).relative_to(DEM_DIR)}")
            except FileNotFoundError as e:
                ok = False
                print(f"{m['label']}（{m['map_mya']} Ma）：缺少。{e}")
        sys.exit(0 if ok else 1)
    files = get_json(RECORD)["files"]
    if not args:
        for f in files:
            print(f"{f['size'] / 1e6:10.1f} MB  {f['key']}")
        return
    f = next((f for f in files if f["key"] == args[0]), None)
    if f is None:
        sys.exit(f"Zenodo 上沒有這個檔案：{args[0]}")
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    out = DEM_DIR / f["key"]
    print(f"下載 {f['key']}（{f['size'] / 1e6:.1f} MB）……")
    urllib.request.urlretrieve(f["links"]["self"], out)
    if out.suffix.lower() == ".zip":
        with zipfile.ZipFile(out) as z:
            z.extractall(DEM_DIR / out.stem)
        print(f"已解壓縮到 sources/paleodem/{out.stem}/")
    print("完成。接著執行 --check 確認年代都已備齊。")


if __name__ == "__main__":
    main(sys.argv[1:])
