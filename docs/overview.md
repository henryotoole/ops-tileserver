# ops-tileserver — Overview

Self-hosted tile-serving infrastructure for `theroot.tech`. It generates and serves map
tiles for multiple consuming apps, which render them with **MapLibre GL JS**. This repo is
the **recipe** (scripts, config, docs); the tiles themselves live on local disk and are
gitignored.

This is deliberately **not** a doctrine project — no dev/prod foundations, no CI/CD. It is a
collection of assembled infrastructure driven by small scripts and `docker`.

## Tilesets

Tilesets are **project-agnostic**: each has its own name, and any number of apps can consume
one.

| Tileset | Type | Zoom | Source | Status |
| ------- | ---- | ---- | ------ | ------ |
| `rover` | vector (MVT) | z3–14 (clients overzoom to ~21) | OpenStreetMap (ODbL) | **built** — proven on Tennessee; full US pending |
| `sentinel-2016` | raster (RGB) | z0–10, land-only | EOX Sentinel-2 cloudless 2016 (CC BY 4.0) | **built & serving** — 609k tiles, WMS + land-mask |

Served at `https://tiles.theroot.tech/<tileset>/{z}/{x}/{y}.<ext>`, with a TileJSON at
`https://tiles.theroot.tech/<tileset>.json`.

## The shape: two pipelines, one serving surface

The two generation pipelines are **asymmetric**:

- **`rover` is real generation** — raw OSM is processed through a custom
  [Tilemaker](rover.md) schema into vector tiles.
- **`sentinel-2016` is subset-and-repackage** — the cloudless mosaic is *already* a global
  tile pyramid, so we fetch only z0–11 and pack it; nothing is rendered.

Both emit a single **PMTiles** archive, and one serving layer ([serving.md](serving.md))
exposes both over public HTTPS.

```mermaid
flowchart LR
  osm["OpenStreetMap<br/>(Geofabrik extract)"] -->|Tilemaker| rover[(rover.pmtiles)]
  eox["EOX cloudless 2016<br/>(WMS/WMTS)"] -->|WMS fetch z0-10, land-only| sent[(sentinel-2016.pmtiles)]
  rover --> pm
  sent --> pm
  subgraph serve["serve/ (always on)"]
    pm["go-pmtiles serve"] --> tr["tiles-traefik"]
  end
  tr --> demux["web_demux (HAProxy)"] --> net((Internet))
  net --> apps["MapLibre apps"]
```

## On disk

| Location | What |
| -------- | ---- |
| repo (`~/projects/ops-tileserver`) | the recipe — tracked in git |
| `/mnt/data_fast/tileserver_data` | big files — sources, build scratch, final tiles (gitignored) |
| `data/` (symlink → above) | how the repo references the big files |
| final tiles | `data/tiles/<tileset>.pmtiles` |

Nothing big ever enters git; tiles are fully regenerable from this recipe.

## Map

| Doc | Covers |
| --- | ------ |
| [serving.md](serving.md) | the always-on serving stack and its wiring into `web_demux` |
| [map-studio.md](map-studio.md) | **(design)** the two-pane AI-assisted map-authoring app that replaces `/preview` |
| [rover.md](rover.md) | the OSM → vector pipeline and its schema |
| [sentinel-2016.md](sentinel-2016.md) | the Sentinel-2 raster pipeline (built & serving) |
| [operations.md](operations.md) | runbook: setup, regeneration, serve up/down |
| [ATTRIBUTION.md](ATTRIBUTION.md) | upstream data-license obligations |
