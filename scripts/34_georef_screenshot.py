"""Georeference the Google Maps satellite screenshot of Kihoto (visual reference only).

Google Maps draws Web Mercator. The URL '@lat,lon,Hm' puts lat/lon at the centre of the map window
and H is the window height on the ground in metres (checked against the on-screen 500 m scale bar:
~106 px -> 4.72 m/px; 4772 m / 1000 px = 4.772 m/px). So:
  pixel size (EPSG:3857 units) = (H / window_height_px) / cos(lat)
  top-left = centre - (W/2, H/2) pixels
Google's interface (side rail, search card, buttons, credit strip) is masked to transparent.
Imagery: (c)2026 Airbus, CNES / Airbus, Maxar Technologies, via Google. Use as a visual reference only:
Google's terms restrict extracting or tracing data from it, so nothing in the analysis is derived from it.
Output: data/processed/google_kihoto_3857.tif (RGBA, EPSG:3857)
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.transform import from_origin

from common import PROC, RAW

# View centre and height in metres, read from the Google Maps URL (@lat,lon,...m)
LAT, LON, VIEW_H_M = -0.7271943, 36.4235144, 4772.0
# Screen areas covered by Google's buttons and labels (x0, y0, x1, y1 in px): made transparent
UI_BOXES = [(0, 0, 72, 1000), (88, 16, 480, 176), (500, 14, 1400, 64), (1440, 10, 1580, 54),
            (92, 900, 172, 980), (1430, 855, 1600, 1000), (730, 985, 1600, 1000), (775, 955, 900, 985)]

def main():
    im = np.asarray(Image.open(RAW / "google_maps" / "kihoto_screenshot.png").convert("RGBA")).copy()
    h, w = im.shape[:2]
    for x0, y0, x1, y1 in UI_BOXES:
        im[y0:y1, x0:x1, 3] = 0
    # Ground metres per pixel, converted to Web Mercator metres (stretched by 1/cos(latitude))
    px = (VIEW_H_M / h) / math.cos(math.radians(LAT))
    cx, cy = Transformer.from_crs(4326, 3857, always_xy=True).transform(LON, LAT)
    # Place the image's top-left corner so its centre falls on the view centre
    tr = from_origin(cx - w / 2 * px, cy + h / 2 * px, px, px)
    out = PROC / "google_kihoto_3857.tif"
    with rasterio.open(out, "w", driver="GTiff", width=w, height=h, count=4, dtype="uint8", crs="EPSG:3857",
                       transform=tr, compress="deflate", photometric="RGB") as dst:
        dst.write(np.moveaxis(im, 2, 0))
        dst.update_tags(SOURCE="Google Maps satellite; imagery (c)2026 Airbus, CNES / Airbus, Maxar Technologies",
                        USE="visual reference only")
        dst.colorinterp = [rasterio.enums.ColorInterp.red, rasterio.enums.ColorInterp.green,
                           rasterio.enums.ColorInterp.blue, rasterio.enums.ColorInterp.alpha]
    print(f"wrote {out}: {w}x{h} px at {px:.3f} m (3857) per px; extent {w * px / 1000:.2f} x {h * px / 1000:.2f} km")

if __name__ == "__main__":
    main()
