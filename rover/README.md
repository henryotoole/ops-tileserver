# rover/ — vector pipeline

Builds `data/tiles/rover.pmtiles`: a custom-schema vector tileset over the continental US,
generated to ~z14 (clients overzoom to ~z21), from **OpenStreetMap** (ODbL).

Generated with [Tilemaker](https://github.com/systemed/tilemaker). The schema — *what OSM
data lands in which layer at which zoom* — is these two files, which you edit and regenerate:

- `config.json` — the layers and their per-layer min/max zoom.
- `process.lua` — the feature rules (railways; footpaths-not-sidewalks; water; public land;
  roads; coastline; state/county boundaries).

Iterate against a single-state extract (~1–3 min); run the full US occasionally (~1–3 h).
`style/` holds a reference MapLibre style for previewing *what data is present* — production
styling lives in each consuming app. Run via `make`. Attribution: `../docs/ATTRIBUTION.md`.
