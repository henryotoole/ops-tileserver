# Operations

Runbook for setup, regeneration, and running the stack. Run commands **from the repo root**
unless noted. The big-file root is `/mnt/data_fast/tileserver_data`, reachable as `data/`.

## First-time setup (fresh machine)

1. **Data tree + symlink**
   ```bash
   mkdir -p /mnt/data_fast/tileserver_data/{sources/{osm,water,sentinel-2016},build,tiles}
   ln -sfn /mnt/data_fast/tileserver_data data
   ```
2. **Toolbox image** (tilemaker/osmium/gdal/pmtiles; ~5–10 min compile)
   ```bash
   docker build -t ops-tileserver/tools:latest tools
   ```
3. **Prerequisites** (shared host infra, not created here): `web_demux` + the `docex-ingress`
   bridge must be up, and `tiles.theroot.tech` must resolve publicly to this host (needed for
   the Let's Encrypt cert — the first `serve` up fails cert issuance otherwise).
4. **Env**: `cp serve/.env.example serve/.env` (optionally set `ACME_EMAIL`).
5. **Bring up serving**
   ```bash
   cd serve && docker compose up -d        # first run obtains the TLS cert
   ```

## Regenerating `rover`

```bash
# 1. (optional) refresh the OSM source
curl -fL -o data/sources/osm/tennessee-latest.osm.pbf \
  https://download.geofabrik.de/north-america/us/tennessee-latest.osm.pbf
# 2. edit rover/config.json and/or rover/process.lua
# 3. build (see docs/rover.md for the full command)
docker run --rm --user "$(id -u):$(id -g)" \
  -v /mnt/data_fast/tileserver_data:/data -v "$PWD/rover:/rover:ro" \
  ops-tileserver/tools:latest \
  tilemaker --input /data/sources/osm/tennessee-latest.osm.pbf \
            --output /data/tiles/rover.pmtiles \
            --config /rover/config.json --process /rover/process.lua
# 4. serve the fresh tiles
docker compose -f serve/docker-compose.yml up -d --force-recreate pmtiles-serve
```

Iterate the schema on a single-state extract (fast); build `us-latest` (slow, add
`--store /data/build/tilemaker-store`) only when the schema settles.

## Generating `sentinel-2016`

Land-only z0–10 mirror of EOX cloudless 2016 via WMS. The mask steps are one-time; the fetch
is resumable (Ctrl-C-safe). Full detail and the bulk-options rationale: [sentinel-2016.md](sentinel-2016.md).

```bash
make -C sentinel-2016 mask-fetch   # one-time: OSM land polygons (~958 MB)
make -C sentinel-2016 mask         # one-time: rasterize -> landmask_z10.png
make -C sentinel-2016 fetch        # land-only WMS pull -> MBTiles (a few hours; resumable)
make -C sentinel-2016 convert      # -> data/tiles/sentinel-2016.pmtiles
make -C sentinel-2016 serve        # recreate pmtiles-serve
```

Keep the `RATE` polite (free non-commercial service); a `BBOX="..."` run validates the whole
pipeline in under a minute first.

## Serving stack

```bash
cd serve
docker compose up -d                                   # up
docker compose down                                    # down (certs/volumes persist)
docker compose logs -f tiles-traefik                   # ACME / routing logs
docker compose up -d --build pmtiles-serve             # after editing pmtiles.Dockerfile
docker compose up -d --force-recreate tiles-traefik    # after editing traefik/dynamic.yml
```

## Gotchas

- **Route edits need a traefik recreate** — `dynamic.yml` is a single-file bind mount, so
  `watch` misses in-place edits (see [serving.md](serving.md)).
- **Any tileset (re)generation** — recreate `pmtiles-serve` so it serves the new file and
  clears its tile cache.
- **TileJSON bounds/center** — currently wrong for rover (a tilemaker bbox artifact); see
  [rover.md](rover.md) "Known refinements" before trusting them.

## Preview

`https://tiles.theroot.tech/preview/` — **Map Studio**, the two-pane data|style authoring app
(see [map-studio.md](map-studio.md)). Edit `rover/preview/index.html` (the app) or
`rover/preview/style.json` (the rover style); both are served live by the `tiles-preview`
container, so a browser refresh is all you need — no rebuild. For the authoring loop, use the
`map-studio` skill.
