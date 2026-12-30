# Attribution & Data Licenses

The **repo** is MIT (see `LICENSE`). The **data** served carries its own obligations, which
apply at *runtime* — in each consuming app's map UI and in the tilesets' TileJSON
`attribution` field — **not** in the repo license. They are recorded here; honor them wherever
the tiles are displayed.

## rover — OpenStreetMap (ODbL)

- **Obligation**: attribute OpenStreetMap; the generated vector tiles are a derived product
  under ODbL.
- **Attribution string**: `© OpenStreetMap contributors`
- **Where**: shown in the MapLibre frontend's attribution control; also set in rover's
  TileJSON `attribution` via `rover/config.json` → `settings.metadata.attribution`.
- **Note**: handing someone the `rover.pmtiles` file carries ODbL; this repo (the public
  pipeline) satisfies the share-back spirit. ODbL does **not** reach the app code or map styles.

## sentinel-2016 — EOX Sentinel-2 cloudless 2016 (CC BY 4.0)

- **Obligation**: attribution only — no non-commercial clause, no share-alike. (That is the
  reason the 2016 vintage was chosen over later CC BY-NC-SA years.)
- **Attribution string**:
  `Sentinel-2 cloudless 2016 by EOX IT Services GmbH — contains modified Copernicus Sentinel data 2016`
- **Where**: the MapLibre frontend whenever the sentinel-2016 basemap is shown; and
  sentinel-2016's TileJSON `attribution`.
- ⚠️ **BY applies to the rendered WMS/WMTS tiles we actually mirror.** EOX's *bulk original
  GeoTIFFs* (the `s3://eox-s2maps` download) are licensed CC BY-**SA** 4.0 (share-alike). We do
  not use that source; if the pipeline ever switches to it, the share-alike obligation attaches.
  See [sentinel-2016.md](sentinel-2016.md) "Licensing & acquisition".

## In practice

A MapLibre app surfaces these via each vector/raster source's `attribution` string, rendered
in the attribution control. Keep the strings above in sync with each tileset's TileJSON
`attribution`.
