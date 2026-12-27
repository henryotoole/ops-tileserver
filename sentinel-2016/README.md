# sentinel-2016/ — raster pipeline

Builds `data/tiles/sentinel-2016.pmtiles`: a global RGB satellite basemap, z0–11, mirrored
from **EOX Sentinel-2 cloudless 2016** (CC BY 4.0 — attribution only).

This is *subset-and-repackage*, not rendering. The mosaic is already a tile pyramid, so we
fetch only z0–11 (~1–2% of the full pyramid; tens of GB) and pack it into one PMTiles file:

1. `fetch.py` — throttled, resumable fetch of z0–11 → a single MBTiles under `data/sources/`.
2. `pmtiles convert` → `data/tiles/sentinel-2016.pmtiles`.

Run via `make` (see Makefile). Attribution obligation: `../docs/ATTRIBUTION.md`.
