"""步驟 5：用 PaleoDEM 繪製地球貼圖，深色與淺色模式各一組，輸出 WebP。

用法：python3 tools/globe/make_textures.py
輸出：assets/globe/{地圖 id}_{dark|light}_{4k|2k}.webp
"""
import numpy as np
from PIL import Image

from common import CONTENT, ROOT, load, load_dem

OUT = ROOT / "assets" / "globe"
SIZES = {"4k": (4096, 2048), "2k": (2048, 1024)}
QUALITY = 82

# (高度下限（公尺）, 深色模式, 淺色模式)，由低到高
BANDS = [
    (-1e9, "#BCDDEE", "#BCDDEE"),   # 深海：淺藍
    (-200, "#DDEFF8", "#DDEFF8"),   # 淺海（大陸棚）：更淺的藍
    (0, "#00D68F", "#00875A"),      # 低地：翡翠綠
    (500, "#B6FF2E", "#3E7D00"),    # 丘陵：酸性綠
    (1500, "#FFD400", "#8A6D00"),   # 高地：工程黃
]


def hexrgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def render(z, mode):
    col = 1 if mode == "dark" else 2
    lut = np.array([hexrgb(b[col]) for b in BANDS], dtype=np.uint8)
    idx = np.digitize(np.nan_to_num(z, nan=-9999), [b[0] for b in BANDS[1:]])
    return Image.fromarray(lut[idx])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for m in load(CONTENT / "globe_maps.json"):
        z, _, _ = load_dem(m["map_mya"])
        for mode in ("dark", "light"):
            img = render(z, mode)
            for tag, size in SIZES.items():
                out = OUT / f"{m['id']}_{mode}_{tag}.webp"
                img.resize(size, Image.LANCZOS).save(out, "WEBP", quality=QUALITY, method=6)
                print(f"{out.relative_to(ROOT)}  {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
