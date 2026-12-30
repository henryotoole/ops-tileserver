# Serving

The always-on part of the system: `serve/docker-compose.yml`. It exposes every tileset under
`data/tiles/` at `https://tiles.theroot.tech`, plus static preview pages.

## Request path

```
Internet → web_demux (HAProxy, host :80/:443, shared preinfra)
         → tiles-traefik      (TLS termination, routing)
         → go-pmtiles serve   (tiles)   |   nginx   (preview pages)
```

`web_demux` is the machine's shared HAProxy — **not** part of this project (it belongs to the
doctrine preinfra on this host). It owns host :80/:443 and routes by domain: it parses
`tiles.theroot.tech` → project label `tiles` → forwards to a container named `tiles-traefik`
on the `docex-ingress` bridge. We borrow that convention even though this isn't a doctrine
project.

## Containers

| Container | Image | Role |
| --------- | ----- | ---- |
| `tiles-traefik` | `traefik:v3.3` | TLS (Let's Encrypt HTTP-01) + routing. On `docex-ingress` + `tiles-internal`. File provider. |
| `tiles-pmtiles` | `ops-tileserver/pmtiles-serve` (go-pmtiles v1.31.2) | Serves `data/tiles/*.pmtiles` as `/{tileset}/{z}/{x}/{y}` + `/{tileset}.json`. Range-reads each single archive; nothing is unpacked. |
| `tiles-preview` | `nginx:alpine` | Serves **Map Studio** (`rover/preview/`, incl. `style.json`) at `/preview`. See [map-studio.md](map-studio.md). |

## TLS & CORS

- **TLS**: traefik's `le` resolver, HTTP-01 challenge over the `web` entrypoint (reachable
  because `web_demux` forwards :80 by Host). Cert stored in
  `serve/traefik/letsencrypt/acme.json` (gitignored). The ACME email is blank to match the
  machine's other traefiks; set it in `serve/.env` if you want expiry notices.
- **CORS**: a traefik `cors` middleware sets `Access-Control-Allow-Origin: *` on responses,
  so MapLibre apps on any origin can fetch tiles.

## Routes

Defined in `serve/traefik/dynamic.yml` (file provider):

| Route | Match (priority) | → service |
| ----- | ---------------- | --------- |
| preview | `Host(tiles.theroot.tech) && PathPrefix(/preview)` (100) | nginx |
| tiles | `Host(tiles.theroot.tech)` (10) | go-pmtiles |

The :80 routers redirect to HTTPS (the ACME challenge on :80 takes precedence).

## ⚠️ Editing routes

`dynamic.yml` is bind-mounted as a **single file**, so editing it replaces the inode and
traefik's `watch` does *not* pick up the change. After editing routes, force a re-read:

```bash
docker compose -f serve/docker-compose.yml up -d --force-recreate tiles-traefik
```

(Only *route* edits need this; tileset changes do not.)

## Up / down

```bash
cd serve
docker compose up -d                     # up (first run obtains the TLS cert)
docker compose down                      # down (certs + named volumes persist)
docker compose logs -f tiles-traefik     # ACME / routing logs
```

After generating or regenerating **any** tileset, recreate the tile server so it serves the
fresh file (and clears its tile cache):

```bash
docker compose -f serve/docker-compose.yml up -d --force-recreate pmtiles-serve
```

## Endpoints

- Tiles: `https://tiles.theroot.tech/<tileset>/{z}/{x}/{y}.<ext>` (`.mvt` for rover)
- TileJSON: `https://tiles.theroot.tech/<tileset>.json`
- Preview: `https://tiles.theroot.tech/preview/`
