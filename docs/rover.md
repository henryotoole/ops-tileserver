# rover — vector pipeline

Builds `data/tiles/rover.pmtiles`: a custom-schema vector tileset over the continental US,
from OpenStreetMap. Generated to **z14**; MapLibre clients overzoom to ~z21.

- **Source**: Geofabrik extracts in `data/sources/osm/*.osm.pbf` — a single US state for
  iteration, `us-latest` for the full build.
- **Tool**: [Tilemaker](https://github.com/systemed/tilemaker) v3.2, in the `tools/` image.
- **License**: OpenStreetMap, ODbL — see [ATTRIBUTION.md](ATTRIBUTION.md).

## Schema

Two files *are* the schema — edit them and regenerate:

- `rover/config.json` — the layers and their per-layer min/max zoom.
- `rover/process.lua` — which OSM tags become which layer feature, and with what attributes.

| Layer | Geom | OSM sources (v1) | Min z | Attributes |
| ----- | ---- | ---------------- | ----- | ---------- |
| `path` | line | `highway=path/footway/cycleway/bridleway/track/steps`, excluding `footway=sidewalk`/`crossing` | 12 | class, name, sac_scale, surface |
| `railway` | line | `railway=rail` (z8); light_rail/subway/tram/narrow_gauge (z12) | 8 | class, service, name |
| `water` | poly | `natural=water`, `water=*`, `landuse=reservoir`, `natural=bay`, `waterway=riverbank` | 4 | class, name |
| `waterway` | line | `waterway=river/canal` (z9); stream/ditch/drain (z12) | 9 | class, name |
| `public_land` | poly | `boundary=protected_area`/`national_park`, `leisure=park`/`nature_reserve`, `landuse=recreation_ground` | 7 | class, name, protect_class, protection_title |
| `transportation` | line | `highway=motorway…service`, ramped by class | 5 | class, name, ref |
| `boundary` | line | `boundary=administrative` + `admin_level` 4/6 | 3 | admin_level, name |

**Styling vs. data.** Attributes are carried generously so restyling (colors, widths, which
classes show) happens in MapLibre/Maputnik with **no rebuild**. Only changing *what data is
selected* (the `process.lua` rules) requires regenerating tiles.

## Build

From the repo root, via the `tools/` image (first-time image build: see
[operations.md](operations.md)):

```bash
docker run --rm --user "$(id -u):$(id -g)" \
  -v /mnt/data_fast/tileserver_data:/data \
  -v "$PWD/rover:/rover:ro" \
  ops-tileserver/tools:latest \
  tilemaker --input /data/sources/osm/<extract>.osm.pbf \
            --output /data/tiles/rover.pmtiles \
            --config /rover/config.json --process /rover/process.lua
```

Then serve the fresh tiles (see [serving.md](serving.md)):
`docker compose -f serve/docker-compose.yml up -d --force-recreate pmtiles-serve`.

**Iteration loop**: edit `process.lua` → build against a *single state* extract (~1–3 min) →
check in the [preview](#preview) → repeat. Run the full US (`us-latest`, ~1–3 h; add
`--store /data/build/tilemaker-store` to stay within this host's RAM) only once the schema
settles.

## Preview

`https://tiles.theroot.tech/preview/` is **Map Studio** — a two-pane app showing the raw data
(left) beside the styled render (right). Use it to design the rover style and to tell whether a
map problem is a data or a style issue. See [map-studio.md](map-studio.md) and the `map-studio`
skill. Source: `rover/preview/`, served by the `tiles-preview` nginx container.

## Known refinements

- **`bounding_box`** — tilemaker's output bbox/center metadata is wrong when all longitudes
  are negative (it reports a degenerate east bound ≈ 0, so the TileJSON `center` lands
  mid-Atlantic). Set an explicit `bounding_box` in `config.json` `settings` for the real US
  build. Does **not** affect tile serving — only the TileJSON hint.
- **`boundary`** — currently a way-level approximation, and sparse (US `admin_level` usually
  lives only on the relation, not member ways). Proper state/county boundaries need
  `relation_scan_function` + `FindInRelation` handling.
- **`public_land`** — the fuzziest layer; its membership rules will be iterated most. **PAD-US**
  (USGS Protected Areas Database) is the authoritative v2 upgrade over OSM for US public land.
