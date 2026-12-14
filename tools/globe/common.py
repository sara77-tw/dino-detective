"""恐龍地圖工具的共用函式。"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "db"
CONTENT = ROOT / "content"
WORK = ROOT / "globe_work"
DEM_DIR = ROOT / "sources" / "paleodem"

PBDB = "https://paleobiodb.org/data1.2"
GWS = "https://gws.gplates.org"

# PBDB 的國家代碼和 ISO 不完全相同，兩種都查
CC_ALIASES = {"UK": "UK,GB", "AA": "AA,AQ"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, obj):
    """與 db/ 既有檔案相同的格式：縮排 2 格、結尾不換行。"""
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def get_json(url, params=None, retries=3, timeout=300):
    if params:
        url = url + "?" + urllib.parse.urlencode(params, safe=",")
    last = None
    for n in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dino-detective/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"HTTP {e.code}：{url}\n{body}") from None
        except Exception as e:
            last = e
            time.sleep(3 * (n + 1))
    raise RuntimeError(f"連線失敗：{url}\n{last}")


def map_species():
    """回傳恐龍地圖標示的物種：時間線上以卡片呈現的物種，加上地圖限定物種（usage 全部為 false）。"""
    return [r for r in load(DB / "species_db.json")
            if r["usage"]["timeline"] or not any(r["usage"].values())]


def query_name(rec):
    """PBDB 查詢用的分類名稱：種用屬名查（包含該屬所有種），其他層級用學名。"""
    if rec["taxon_rank"] == "種":
        return rec["taxonomy"]["genus"]
    return rec["name_sci"]


def era_ranges():
    eras = load(DB / "eras_db.json")
    return {r["id"]: (r["time_range"]["start_mya"], r["time_range"]["end_mya"]) for r in eras}


def map_for_age(age_max, age_min, maps, ranges):
    """依產地年代範圍的中點，找出它所屬的地圖；橫跨兩張地圖的年代範圍另外回報。"""
    mid = (age_max + age_min) / 2
    own, touched = None, set()
    for m in maps:
        for e in m["eras"]:
            s, t = ranges[e]
            if s >= mid >= t:
                own = m["id"]
            if s > age_min and age_max > t:      # 只在邊界相接的不算橫跨
                touched.add(m["id"])
    return own, sorted(touched)


def find_dem(age):
    """在 sources/paleodem/ 中找出檔名年代等於 age 的 PaleoDEM 檔案。"""
    hits = []
    for p in DEM_DIR.rglob("*"):
        if p.suffix.lower() not in (".nc", ".tif", ".tiff", ".grd"):
            continue
        m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*Ma", p.name, re.I)
        if m and float(m.group(1)) == float(age):
            hits.append(p)
    if not hits:
        raise FileNotFoundError(f"sources/paleodem/ 裡找不到 {age} Ma 的 PaleoDEM 檔案")
    hits.sort(key=lambda p: len(p.name))
    return hits[0]


def load_dem(age):
    """讀取 PaleoDEM，回傳 (高度陣列[lat, lon]，緯度陣列，經度陣列)，緯度由北到南、經度由西到東。"""
    import numpy as np
    p = find_dem(age)
    if p.suffix.lower() in (".nc", ".grd"):
        import xarray as xr
        ds = xr.open_dataset(p)
        var = max((v for v in ds.data_vars if ds[v].ndim == 2), key=lambda v: ds[v].size)
        da = ds[var]
        ydim, xdim = da.dims
        z = da.values.astype("float32")
        lat = ds[ydim].values.astype("float64")
        lon = ds[xdim].values.astype("float64")
    else:
        import rasterio
        with rasterio.open(p) as src:
            z = src.read(1).astype("float32")
            b = src.bounds
            h, w = z.shape
            lat = np.linspace(b.top, b.bottom, h, endpoint=False) - (b.top - b.bottom) / h / 2
            lon = np.linspace(b.left, b.right, w, endpoint=False) + (b.right - b.left) / w / 2
    if lat[0] < lat[-1]:
        z, lat = z[::-1], lat[::-1]
    if lon[-1] - lon[0] >= 360 - 1e-6:      # 經度 -180 與 180 重複的格線，去掉最後一欄
        z, lon = z[:, :-1], lon[:-1]
    lon = ((lon + 180) % 360) - 180
    order = np.argsort(lon)
    return z[:, order], lat, lon[order]


def sample_dem(dem, lat, lng):
    import numpy as np
    z, la, lo = dem
    i = int(np.abs(la - lat).argmin())
    j = int(np.abs(lo - (((lng + 180) % 360) - 180)).argmin())
    return float(z[i, j])
