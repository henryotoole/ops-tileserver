# sentinel-2016 — raster pipeline

> **Status: BUILT and SERVING.** Live at `https://tiles.theroot.tech/sentinel-2016`. The full
> land-only pull completed on 2026-12-29: **609,289 tiles, z0–10, 0 failures** (11,927 EOX
> requests — 10,887 WMS blocks + 1,040 sparse GETs), packed to a 5.4 GB PMTiles. Re-run the
> steps in [To run it](#to-run-it) only to refresh.

Builds `data/tiles/sentinel-2016.pmtiles`: an RGB satellite basemap, **z0–10, land-only**,
mirrored from **EOX Sentinel-2 cloudless 2016**.

- **License**: the rendered 2016 WMS/WMTS layer is CC BY 4.0 — attribution only. This is *why*
  the 2016 vintage was chosen over later years, which are CC BY-NC-SA (non-commercial +
  share-alike). See [ATTRIBUTION.md](ATTRIBUTION.md), and the licensing note below for a
  wrinkle on the *bulk* data.
- **Not generation — subset & repackage.** The cloudless mosaic is already a global tile
  pyramid (z0–~14). We take only z0–10 over land, so there is no compositing or rendering —
  the asymmetric counterpart to [rover](rover.md), which is true generation.
- **Why z10, not z11+?** The mosaic is natively 10 m (~z13–14); at z10 it is already 152 m/px.
  z10 is a fine basemap ceiling and clients overzoom past it like they do for rover. Capping
  here is the single biggest lever on fetch size (the z11 level alone is 4.2 M tiles).
- **Why land-only, and how "every island" is guaranteed.** Open ocean is most of the planet
  and not worth mirroring, but the coverage requirement is *all islands*. Tile selection uses
  the **complete** OSM land polygons (the simplified builds drop small islands) rasterized to
  the tile grid with **ALL_TOUCHED**, so any island — even one smaller than a tile — marks its
  tile. Validated against a set of deliberately tiny/remote islands (Rockall, Bouvet,
  Clipperton, Midway/Kure atolls, …): all present.

## Approach

1. **Land mask** — `make_mask.sh` (gdal, in the `tools/` image) rasterizes the complete OSM
   land polygons to a tile-grid bitmap at the max zoom → `landmask/landmask_z10.png`.
   `fetch.py` OR-downsamples it for every coarser zoom (a tile is land if any finer tile it
   contains is land, so no island is lost when zooming out).
2. **Bulk fetch** — `sentinel-2016/fetch.py --wms` walks the land tiles and pulls them from
   EOX's free service into one MBTiles under `data/sources/sentinel-2016/`:
   - **WMS block requests** are the bulk path: one `GetMap` returns a 2048×2048 image = an 8×8
     block of 64 tiles, sliced locally. This cuts request count ~64× versus per-tile GETs
     while hitting the *same* free service, and the slices line up with the native tile grid
     pixel-for-pixel (verified, ~0.002 RMSE).
   - **Pure-ocean blocks are skipped** entirely (no request).
   - **Sparse blocks** (a lone island, ≤3 land tiles) fall back to per-tile WMTS GETs rather
     than pulling a whole block image for a couple of tiles.
   - The MBTiles file *is* the resume store: present tiles are skipped, so it is safe to
     Ctrl-C and re-run.
3. `pmtiles convert` (from the `tools/` image) → `data/tiles/sentinel-2016.pmtiles`.
4. Recreate `pmtiles-serve` to serve it (see [serving.md](serving.md)).

Served at `https://tiles.theroot.tech/sentinel-2016/{z}/{x}/{y}.jpg` by the same go-pmtiles
server as rover. `fetch.py` is stdlib-only for the plain GET path; the `--wms` path also uses
Pillow + numpy (present on the host) for slicing and the mask.

## Pinned source (resolved from the capabilities doc)

The 2016 vintage is **not** a year-suffixed layer — the year suffixes (`s2cloudless-2017` …)
start at 2017. The **bare, unsuffixed** layer is 2016; its WMTS title is literally
"Sentinel-2 cloudless layer for 2016 by EOX". We use its Web Mercator variant:

| Field | Value |
| ----- | ----- |
| Layer id | `s2cloudless_3857` |
| TileMatrixSet | `GoogleMapsCompatible` (EPSG:3857, top-left origin, levels 0–21) |
| Format | `image/jpeg` → `.jpg` |
| Tile URL | `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg` |

Because GoogleMapsCompatible has a top-left origin, WMTS `TileRow` = XYZ `y` and `TileCol` =
XYZ `x` — the request needs no flip. MBTiles storage *does* flip (`tms_row = 2**z − 1 − y`);
`fetch.py` handles that, and go-pmtiles reads the TMS convention back correctly (verified
byte-for-byte against a direct EOX download).

## Licensing & acquisition (decided)

- **The rendered 2016 layer is CC BY 4.0** (attribution only). Later vintages (2017–2024+) are
  **CC BY-NC-SA** (non-commercial + share-alike) — deliberately avoided. We serve the WMS/WMTS
  rendered tiles, so this is the licence that applies to what we mirror.
- ⚠️ **The bulk *source data* is CC BY-SA 4.0**, not plain BY — EOX's 2017 post licenses the
  original GeoTIFFs as ShareAlike (see below). If we ever switch to the bulk GeoTIFF path, that
  stricter licence attaches. The reason 2016 was chosen still holds (it dodges the
  *NonCommercial* term of 2017+), but "attribution only" is specifically a property of the
  rendered layer.

### Bulk options considered (why WMS + land-mask won)

| Option | Verdict |
| ------ | ------- |
| Per-tile WMTS GETs, z0–11 global | The naïve path: ~5.6 M requests, ~13 days at 5 req/s. Rejected. |
| **WMS block requests + land-mask + z10 cap** | **Chosen.** ~609 k land tiles → tens of thousands of requests, a few hours, same free service, no licence/projection change. |
| S3 bulk GeoTIFFs (`s3://eox-s2maps`) | Real bulk source, but **requester-pays** (AWS creds + egress), **EPSG:4326** (needs reproject+retile → becomes *generation*), 512 px metatiled, z7–13 only, and **CC BY-SA**. Heaviest path; not worth it for a z10 basemap. |
| Buy the single-file product | EOX sells the 2016 mosaic (~€1.5 k GeoPackage, ~€10 k full GeoTIFF). Money instead of time; cleanest data. Not pursued. |

References:
- WMTS capabilities (the 2016 layer is the bare `s2cloudless` / `s2cloudless_3857`): <https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml>
- WMS endpoint (the bulk `GetMap` path): <https://tiles.maps.eox.at/wms>
- EOX cloudless product + licensing: <https://cloudless.eox.at/>
- Bulk GeoTIFFs on S3 (CC BY-SA, requester-pays): <https://eox.at/2017/03/sentinel-2-cloudless-original-tiles-available/>
- OSM complete land polygons (the mask source): <https://osmdata.openstreetmap.de/data/land-polygons.html>

## To run it

From the repo root (or anywhere — the Makefile resolves paths). The mask steps are one-time:

```bash
make -C sentinel-2016 mask-fetch   # download complete OSM land polygons (~958 MB), one-time
make -C sentinel-2016 mask         # rasterize -> landmask_z10.png (gdal, ~20 s)
make -C sentinel-2016 fetch        # land-only WMS pull -> MBTiles (resumable; a few hours)
make -C sentinel-2016 convert      # pmtiles convert -> data/tiles/sentinel-2016.pmtiles
make -C sentinel-2016 serve        # recreate pmtiles-serve to serve the new file
```

Overridable: `RATE` (req/s, default 5), `ZMAX` (default 10 — **re-run `make mask` if changed**,
since the mask is built at `ZMAX`), and `BBOX="minlon minlat maxlon maxlat"` for a regional
run. `make -C sentinel-2016 test` runs the offline unit tests.

### Scale & politeness

- **Land-only z0–10 is 609,289 tiles** (vs 1.4 M including ocean, vs 5.6 M for the old z0–11
  global plan). Via WMS block batching that is on the order of tens of thousands of requests —
  a few hours at a polite rate, not days.
- This is a free, **non-commercial** service. Keep the rate modest, rely on resumability
  rather than parallelism, and **consider a heads-up to EOX** before the full mirror.
- A `BBOX` run (e.g. Hawaii `"-178.5 18.5 -154.5 28.5"`) validates the whole pipeline in under
  a minute before committing to the global pull.
- Storage: tens of GB on `/mnt/data_fast` (well under the 100 GB ceiling). The mask source
  shapefile (~1.3 GB unzipped) also lives under `data/sources/sentinel-2016/landmask/`.
