# sentinel-2016 — raster pipeline (planned)

> **Status: designed, not yet built.** The serving layer already supports it; this doc
> records the decided approach so it isn't lost.

Builds `data/tiles/sentinel-2016.pmtiles`: a global RGB satellite basemap, **z0–11**,
mirrored from **EOX Sentinel-2 cloudless 2016**.

- **License**: CC BY 4.0 — attribution only. This is *why* the 2016 vintage was chosen over
  later years, which are CC BY-NC-SA (non-commercial + share-alike). See
  [ATTRIBUTION.md](ATTRIBUTION.md).
- **Not generation — subset & repackage.** The cloudless mosaic is already a global tile
  pyramid (z0–~14). We need only z0–11 (~1–2 % of the bytes, tens of GB), so we fetch that
  slice and pack it. There is no cloud compositing or rendering — the asymmetric counterpart
  to [rover](rover.md), which is true generation.

## Planned approach

1. A small, throttled, **resumable** fetcher (`sentinel-2016/fetch.py`) pulls z0–11 from EOX's
   free non-commercial WMTS into a single MBTiles under `data/sources/sentinel-2016/`.
2. `pmtiles convert` (from the `tools/` image) → `data/tiles/sentinel-2016.pmtiles`.
3. Recreate `pmtiles-serve` to serve it (see [serving.md](serving.md)).

Served at `https://tiles.theroot.tech/sentinel-2016/{z}/{x}/{y}.<jpg|webp>` by the same
go-pmtiles server as rover.

## Licensing & acquisition (decided)

- **2016 is CC BY 4.0** (attribution only). Later vintages (2017–2024+) are **CC BY-NC-SA**
  (non-commercial + share-alike) — deliberately avoided to dodge that complexity for a
  self-hosted mirror.
- **Free path = the WMTS, not a bulk download.** EOX's bulk S3/HTTP data delivery is now a
  paid commercial product (~€10k for the global mosaic); the free, non-commercial offering is
  the WMTS/WMS tile service. The 2016 vintage was *also* separately published for direct
  download (see the 2017 post below) — a possible alternate source, still CC BY 4.0.

References:
- WMTS capabilities (find the 2016 layer here): <https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml>
- EOX cloudless product + licensing: <https://cloudless.eox.at/>
- "original tiles available" — 2016 data published for download: <https://eox.at/2017/03/sentinel-2-cloudless-original-tiles-available/>

## Open items before building

- Pin the exact 2016 WMTS **layer id** (likely `s2cloudless-2016` or similar) and tile
  **format** (JPEG vs WebP) from the capabilities doc above.
- Politeness: z0–11 global is ~1–2 M tile requests against a free service — throttle, make the
  fetch **resumable**, and consider a heads-up to EOX.
- Storage: tens of GB on `/mnt/data_fast` (well under the 100 GB ceiling).
