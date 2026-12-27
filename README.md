# ops-tileserver

Self-hosted tile-serving infrastructure for `theroot.tech`. This repository is the
**recipe** — scripts, configuration, and docs — not the tiles themselves. The large,
regenerable tile artifacts live on fast local disk (`/mnt/data_fast`) and are gitignored.

## Tilesets

The server publishes project-agnostic **tilesets**, each addressed by its own name so any
number of consuming apps can share one:

| Tileset | Type | Source | Served at |
| ------- | ---- | ------ | --------- |
| `sentinel-2016` | raster RGB basemap, z0–11 | EOX Sentinel-2 cloudless 2016 (CC BY 4.0) | `tiles.theroot.tech/sentinel-2016/{z}/{x}/{y}` |
| `rover` | vector, custom OSM schema, z0–14 | OpenStreetMap (ODbL) | `tiles.theroot.tech/rover/{z}/{x}/{y}` |

Clients render with MapLibre GL JS.

## Layout

| Path | Purpose |
| ---- | ------- |
| `serve/` | the long-running serving stack (traefik + go-pmtiles serve) |
| `sentinel-2016/` | raster pipeline — fetch EOX tiles → `sentinel-2016.pmtiles` |
| `rover/` | vector pipeline — Tilemaker schema (`config.json` + `process.lua`) → `rover.pmtiles` |
| `tools/` | toolbox container image (tilemaker, gdal, osmium, pmtiles) |
| `docs/` | overview docs: architecture, operations, attribution |
| `data/` | symlink → `/mnt/data_fast/tileserver_data` (gitignored; big files live here) |

## Recipe, not artifacts

The repo versions only small text. Tile files (`*.pmtiles`), source data (`*.osm.pbf`,
water-polygon shapefiles), and intermediates (`*.mbtiles`) are big and fully regenerable
from this recipe, so they are gitignored and kept under `data/`. Git history is therefore
a clean record of how the tilesets' *recipes* evolve.

See `docs/` for detail and `docs/ATTRIBUTION.md` for upstream data-license obligations.
