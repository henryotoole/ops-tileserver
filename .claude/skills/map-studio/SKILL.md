---
name: map-studio
description: >-
  AI-assisted authoring of theroot.tech maps with the two-pane Map Studio (left = data
  inspector, right = styled render). Use whenever changing how a map looks or what it shows:
  restyling rover (colors, widths, which features appear, zoom ramps), editing the GL style,
  deciding whether a missing/ugly feature is a data problem or a style problem, or adding/removing
  what the vector tiles carry. Triggers on "restyle the map", "change the map colors/look",
  "why isn't X showing on the map", "make roads thinner", "add <feature> to the map", "iterate the
  rover style/schema", even when Map Studio is not named.
---

# Map Studio — the map authoring loop

Map Studio is a two-pane app at **https://tiles.theroot.tech/preview/** for iterating maps on
theroot.tech tiles. Full design/reference: `docs/map-studio.md`. Read it if you need the why;
this skill is the *how*.

## The one decision: which stage owns the change?

Every map change is either **data** (Stage 1, tiling) or **style** (Stage 2, styling). Getting
this right is the whole game, because the two have very different costs. The two panes tell you
which stage you're in at a glance:

| What you see / want | Stage | Edit | Then | Cost |
| ------------------- | ----- | ---- | ---- | ---- |
| Feature is **in the left pane** but wrong/absent on the right → it's **presentation** | 2 — style | `rover/preview/style.json` | refresh the browser | **instant** |
| Feature is **missing from the left pane** too → the data isn't in the tiles → it's **content** | 1 — data | `rover/process.lua` (+ `rover/config.json`) | rebuild TN tiles, recreate server | **~1–3 min** |

If you're unsure, look at the **left pane** first (toggle its source-layer checkboxes, click a
feature to read its attributes). The left pane is ground truth for what Stage 1 produced.

## Stage 2 — style (the common case, instant)

The canonical style is **`rover/preview/style.json`** (a full MapLibre GL style; it's what the
right pane and all consuming apps load, served at `/preview/style.json`). It is bind-mounted into
the serving container, so:

1. Edit `rover/preview/style.json` (paint/layout, add/remove/reorder style layers, zoom ramps).
   You can only style on **source layers and fields the tiles actually carry** — check the left
   pane or `rover.md`'s layer table. Layers paint in array order (later = on top).
2. **Refresh the browser.** No rebuild, no container action — nginx serves the file live.
3. Labels need a `glyphs` source before any `symbol` layer — the starter style is label-free;
   add glyphs first if introducing text.

## Stage 1 — data (only when the tiles lack what you need, ~1–3 min)

Changes *what is selected into the tiles*. See `rover.md` (schema) and `operations.md` (build).

1. Edit `rover/process.lua` (what OSM maps to which source layer + attributes) and/or
   `rover/config.json` (per-layer min/max zoom).
2. **Rebuild the Tennessee extract** (Map Studio is TN-scoped for speed — do NOT rebuild us-latest
   to iterate):
   ```bash
   docker run --rm --user "$(id -u):$(id -g)" \
     -v /mnt/data_fast/tileserver_data:/data -v "$PWD/rover:/rover:ro" \
     ops-tileserver/tools:latest \
     tilemaker --input /data/sources/osm/tennessee-latest.osm.pbf \
               --output /data/tiles/rover.pmtiles \
               --config /rover/config.json --process /rover/process.lua
   ```
3. Recreate the tile server so it serves the new tiles and clears its cache:
   ```bash
   docker compose -f serve/docker-compose.yml up -d --force-recreate pmtiles-serve
   ```
4. Refresh the browser — both panes update. A new source layer appears as a new left-pane toggle
   automatically (the inspector is schema-driven from the TileJSON's `vector_layers`).

## Guardrails

- **Tennessee only.** Keep iterating on the TN extract; full-US (`us-latest`, ~1–3 h) is a
  separate, deliberate build, never part of the loop.
- **One style, shared.** `rover/preview/style.json` is also what consuming apps load — don't fork
  a studio-only copy.
- Commit style and schema changes like any code; the tiles themselves are gitignored (regenerable).
