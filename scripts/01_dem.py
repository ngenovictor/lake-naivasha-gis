"""Fetch Copernicus GLO-30 DEM for the watershed box from Planetary Computer.

Reads only the needed window of each COG via /vsicurl and mosaics it with gdalwarp.
Output: data/processed/dem_glo30_4326.tif (and a UTM 37S copy at 30 m).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import planetary_computer as pc
from pystac_client import Client

from common import PROC, RAW, UTM, WATERSHED_BBOX

def main():
    PROC.mkdir(parents=True, exist_ok=True)
    (RAW / "copdem").mkdir(parents=True, exist_ok=True)
    # Find the GLO-30 tiles covering the watershed box (Planetary Computer STAC; URLs signed for download)
    cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
    items = list(cat.search(collections=["cop-dem-glo-30"], bbox=WATERSHED_BBOX).items())
    # GDAL reads the tiles straight from the web (/vsicurl/), no local copies
    hrefs = ["/vsicurl/" + it.assets["data"].href for it in items]
    print(f"{len(items)} tiles:", [it.id for it in items])

    out = PROC / "dem_glo30_4326.tif"
    minx, miny, maxx, maxy = WATERSHED_BBOX
    # Mosaic the tiles and clip to the watershed box, still in lon/lat
    subprocess.run(["gdalwarp", "-overwrite", "-te", str(minx), str(miny), str(maxx), str(maxy),
                    "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", "-multi", *hrefs, str(out)], check=True)
    utm = PROC / "dem_glo30_utm.tif"
    # Reproject to UTM 37S on a 30 m grid (bilinear suits continuous heights)
    subprocess.run(["gdalwarp", "-overwrite", "-t_srs", UTM, "-tr", "30", "30", "-r", "bilinear",
                    "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", str(out), str(utm)], check=True)
    print("wrote", out, utm)

if __name__ == "__main__":
    main()
