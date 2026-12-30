# Map Studio — AI-assisted map authoring

> **Status: BUILT and SERVING** at `https://tiles.theroot.tech/preview/` (replaced the old
> single-pane preview). Frontend: `rover/preview/index.html`; style: `rover/preview/style.json`;
> operational loop: the `map-studio` skill under `.claude/`. This doc is the design/reference.

A small, static, two-pane web app for authoring maps on `theroot.tech` tiles with an AI in the
loop. It makes the two stages of map-making **visible side by side** so a human or an agent can
see *what the data is* and *how it renders* at the same time — and, crucially, tell which of the
two stages a problem belongs to.

## The two stages (and why the split matters)

Map-making splits cleanly into **data vs. style** — the foundational idea of vector tiles. The
seam between them is already stated in [rover.md](rover.md): *restyling needs no rebuild; only
changing what data is selected does.* That sentence **is** the boundary between these stages.

| | Stage 1 | Stage 2 |
| --- | ------- | ------- |
| Name | **Tiling** / vector-tile generation ("baking") | **Styling** + client-side **rendering** |
| What | raw OSM → vector tiles, on the backend | vector tiles → pixels on the GPU, in the browser |
| Driven by | the **schema**: `rover/process.lua` + `config.json` | the **style**: a MapLibre GL `style.json` |
| Unit | **source layers** (the layers *in* the tiles: `water`, `path`, …) | **style layers** (entries that paint a source layer) |
| Tool | Tilemaker | MapLibre GL |
| Cost to change | **slow** — regenerate tiles | **instant** — reload the style, no rebuild |

So: *tiling* emits **source layers** (data); *styling* maps those to **style layers** that get
**rendered** (presentation). (Note "render → raster" here means pixels drawn on the canvas at
runtime — distinct from `sentinel-2016`, which is raster *tiles* baked server-side.)

```mermaid
flowchart LR
  osm["raw OSM"] -->|"Stage 1: tiling<br/>(process.lua)"| vt[("vector tiles<br/>source layers")]
  vt -->|"Stage 2: styling + render<br/>(style.json)"| px["rendered map"]
  vt -. observed by .-> L["LEFT pane<br/>data inspector"]
  px -. observed by .-> R["RIGHT pane<br/>styled render"]
```

## The app: two MapLibre maps, one source

Both panes render the **same** vector source (e.g. `rover`), synchronized (shared
center/zoom/bearing via one map driving the other).

### Scope: Tennessee only

The studio renders a **Tennessee-only** rover build, not the full US. This is deliberate: the
whole point of the app is a tight iteration loop, and the slow half of that loop is a Stage-1
tile rebuild — a single-state (Tennessee) extract rebuilds in ~1–3 min vs ~1–3 h for `us-latest`
(see [rover.md](rover.md) "Build"). Styling (Stage 2) is already instant regardless of extent, so
a small data footprint costs nothing on the right pane and makes the left-pane/data side quick to
re-bake. Tennessee is also already the proven rover extract, and the current preview centers on
Nashville. Scaling the studio to a larger extent is a later concern, not an iteration-loop one.

### Left pane — data inspector (Stage 1 output)

Shows *only what the tiles contain*, ignoring style entirely:
- Every source layer drawn in a flat neutral form — black fill / black outline / black line —
  so presence, not prettiness, is what you read.
- A **checkbox per source layer** to show/hide it.
- **Click a feature → attribute readout** (its `source-layer` + properties). rover carries
  attributes generously *for* styling, so seeing them here is how you know what you can style on.
- **Schema-driven:** the layer list and fields come from the TileJSON's `vector_layers`
  (`https://tiles.theroot.tech/rover.json`), not a hardcoded list — so the inspector works for
  any vector tileset, not just rover. *(Open item: confirm go-pmtiles surfaces `vector_layers`
  in the TileJSON; if not, read it from the pmtiles metadata or tilemaker config.)*

This is a dedicated, controllable version of what Maputnik calls "Inspect mode."

### Right pane — styled render (Stage 2 output)

The real project **`style.json`** applied to the same source — the actual map a consuming app
would show. This is the artifact the AI edits.

## The AI-assisted loop

The point of two panes is **stage diagnosis** — the decision an agent must get right and fast:

| Symptom | Stage | Fix | Rebuild? |
| ------- | ----- | --- | -------- |
| Feature **missing from the left** pane | Stage 1 (data) | edit `rover/process.lua` | **yes** (slow) |
| Feature **on the left, wrong on the right** | Stage 2 (style) | edit the `style.json` | **no** (instant) |

Loop: the agent edits the `style.json` (right pane updates on reload); when something can't be
styled because the data isn't there, the left pane shows it, and the agent switches to
`process.lua` + a tile rebuild. The two panes keep "is this a data gap or a style gap?" a
glance, not a guess.

## The project style artifact

Stage 2 needs a real, versioned GL style (`rover/config.json` is the Tilemaker config, not a GL
style). The canonical style is **`rover/preview/style.json`** — tracked in git, co-located with
the app, and bind-mounted into the serving container so it is served at `/preview/style.json`. It
is the hand-off point: Map Studio's right pane **and** consuming MapLibre apps load the same file
(`https://tiles.theroot.tech/preview/style.json`). It starts label-free (no `glyphs` dependency);
add a glyphs source before any `symbol` layer.

## Serving / wiring

- **Served at `/preview`** (route kept, not renamed) by the existing `tiles-preview` nginx
  container (`serve/docker-compose.yml`), behind `tiles-traefik`. No new container or backend —
  it's a browser app hitting the already-CORS-enabled tile endpoints.
- Assets stayed in `rover/preview/` (`index.html` + `style.json`); the single existing bind mount
  serves both, so there was no compose/route churn. A style edit is picked up on browser refresh
  (nginx serves the bind-mounted file live — no container action). The old debug `index.html` was
  the left pane's ancestor.

## The skill

`map-studio`, under `.claude/skills/`. Trigger: the user wants to design/iterate a map's look or
change what it shows. It routes the agent to this app, the **stage-diagnosis table** above, and
which file to edit per stage (`rover/preview/style.json` vs `rover/process.lua`) with each one's
cost. The skill holds the *operational thread*; this doc holds the design.

## Resolved decisions & possible next steps

Decisions baked in: route **`/preview`**; inspector is **schema-driven** (the served TileJSON
does expose `vector_layers`); canonical style at **`rover/preview/style.json`**; style refresh is
**reload-on-refresh** (nginx serves it live).

Possible later work (not blocking): an in-page style editor (vs. edit-file-and-refresh); a
`glyphs` source + label layers; a draggable pane divider; generalizing the picker beyond `rover`
to any served tileset.
