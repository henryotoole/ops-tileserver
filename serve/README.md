# serve/ — the serving stack

The only long-running part of the system. A docker-compose stack of two containers:

- **`tiles-traefik`** — terminates TLS (Let's Encrypt) and routes `tiles.theroot.tech`.
  Joins the host's `docex-ingress` bridge so the machine's `web_demux` HAProxy forwards to
  it, exactly like a doctrine project's traefik. (This project is *not* a doctrine project,
  but it borrows that proven routing convention — `web_demux` parses `tiles.theroot.tech` →
  project `tiles` → container `tiles-traefik`.)
- **`pmtiles-serve`** — [go-pmtiles](https://github.com/protomaps/go-pmtiles) `pmtiles serve`,
  serving every `*.pmtiles` under `data/tiles/` as `/{tileset}/{z}/{x}/{y}` plus a TileJSON
  at `/{tileset}.json`.

Nothing is unpacked to disk: `pmtiles serve` answers each tile request via a range read into
the single `.pmtiles` file.
