# sentinel-2016/ — raster pipeline

Builds `data/tiles/sentinel-2016.pmtiles`: an RGB satellite basemap, **z0–10, land-only**,
mirrored from **EOX Sentinel-2 cloudless 2016**. Full design: `../docs/sentinel-2016.md`.

This is *subset-and-repackage*, not rendering. The mosaic is already a tile pyramid, so we
fetch only the slice we serve — capped at z10 and restricted to land (every island included,
via an OSM land-polygon mask) — and pack it into one PMTiles file.

Files:
- `fetch.py` — resumable fetcher. `--wms` mode pulls land tiles via WMS block requests (64
  tiles/request) with a per-tile GET fallback for lone islands. Stdlib-only for the plain GET
  path; `--wms` also uses Pillow + numpy.
- `make_mask.sh` — rasterizes the complete OSM land polygons to the tile-grid land bitmap
  (`ALL_TOUCHED`, so sub-tile islands still count). Runs in the `tools/` image (gdal).
- `test_fetch.py` — offline unit tests (`python3 -m unittest`).

Run via `make` (see `Makefile`):

```bash
make mask-fetch   # one-time: download OSM land polygons (~958 MB)
make mask         # one-time: rasterize -> landmask_z10.png
make fetch        # land-only WMS pull -> MBTiles (resumable)
make convert      # pmtiles convert -> data/tiles/sentinel-2016.pmtiles
make serve        # recreate pmtiles-serve
```

Attribution obligation: `../docs/ATTRIBUTION.md`.
