#!/usr/bin/env python3
"""Throttled, resumable fetcher for the EOX Sentinel-2 cloudless 2016 mosaic.

Mirrors zoom levels z0-z11 of EOX's free WMTS into a single MBTiles archive,
which `pmtiles convert` then packs into data/tiles/sentinel-2016.pmtiles. This
is subset-and-repackage, not rendering: the mosaic is already a global tile
pyramid, so we only pull the slice we serve.

Why the bare `s2cloudless` layer? Its WMTS title is literally "Sentinel-2
cloudless layer for 2016 by EOX" -- the unsuffixed layer is the 2016 vintage,
which is CC BY 4.0 (attribution only). The year-suffixed layers (s2cloudless-2017
and later) are CC BY-NC-SA and deliberately avoided. We use the `_3857` Web
Mercator variant on the GoogleMapsCompatible matrix set so tiles line up 1:1 with
standard XYZ / MapLibre tiles. See ../docs/sentinel-2016.md and ../docs/ATTRIBUTION.md.

Stdlib only (urllib + sqlite3) so it runs as `python3 fetch.py` on the host with
no pip install and no container -- the fetch is pure HTTP + SQLite.

Resumability: the MBTiles file *is* the progress store. A tile already present is
skipped; a missing tile (never fetched, or a prior failure) is (re)fetched. Safe
to Ctrl-C and re-run -- it picks up where it left off.

Politeness: single-threaded with a configurable request rate (default 5 req/s)
against a free non-commercial service. Full global z0-11 is ~5.6M tiles; throttle
accordingly and consider a heads-up to EOX before a full run.
"""

from __future__ import annotations

import argparse
import http.client
import math
import signal
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

# Transient read/connection errors worth a retry. Note http.client.IncompleteRead
# (a truncated response body) is an HTTPException, NOT an OSError, so it must be
# named explicitly -- it is the error that killed an early full run.
RETRYABLE = (urllib.error.URLError, http.client.HTTPException, OSError)

# ── Defaults (the decided EOX 2016 source; see module docstring) ────────────
DEFAULT_BASE_URL = "https://tiles.maps.eox.at/wmts/1.0.0"
DEFAULT_WMS_URL = "https://tiles.maps.eox.at/wms"
DEFAULT_LAYER = "s2cloudless_3857"
DEFAULT_MATRIXSET = "GoogleMapsCompatible"
DEFAULT_MBTILES = "data/sources/sentinel-2016/sentinel-2016.mbtiles"
# Identify ourselves politely. Deliberately no personal data -- project/domain only.
USER_AGENT = "ops-tileserver/1.0 (+https://theroot.tech; self-hosted non-commercial mirror)"

# Web Mercator (EPSG:3857) latitude limit -- the mosaic covers this full extent.
WEBMERC_LAT = 85.0511287798066
# Half-width of the EPSG:3857 world square, in metres (the XYZ grid origin is its
# top-left corner, at (-ORIGIN_M, +ORIGIN_M)).
ORIGIN_M = 20037508.342789


# ── Tile math (standard XYZ / slippy, origin top-left = WMTS GoogleMapsCompatible) ──
def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    """Return the (x, y) XYZ tile containing a lon/lat at zoom z."""
    lat = max(min(lat, WEBMERC_LAT), -WEBMERC_LAT)
    n = 2**z
    x = int((lon + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(x, n - 1)), max(0, min(y, n - 1))


def tile_bounds(z: int, bbox: tuple[float, float, float, float] | None):
    """Return (x0, x1, y0, y1) inclusive XYZ tile bounds for zoom z.

    bbox is (min_lon, min_lat, max_lon, max_lat). None means the whole globe.
    """
    n = 2**z
    if bbox is None:
        return 0, n - 1, 0, n - 1
    min_lon, min_lat, max_lon, max_lat = bbox
    x0, y1 = lonlat_to_tile(min_lon, min_lat, z)  # min lat -> bottom -> max y
    x1, y0 = lonlat_to_tile(max_lon, max_lat, z)  # max lat -> top   -> min y
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    return x0, x1, y0, y1


def count_tiles(min_z: int, max_z: int, bbox) -> int:
    total = 0
    for z in range(min_z, max_z + 1):
        x0, x1, y0, y1 = tile_bounds(z, bbox)
        total += (x1 - x0 + 1) * (y1 - y0 + 1)
    return total


def block_bbox_3857(z: int, bx: int, by: int, bw: int, bh: int):
    """3857 (minx, miny, maxx, maxy) for a bw x bh block whose NW tile is (bx, by).

    Validated against the native WMTS tile grid: a WMS GetMap over this bbox at
    256*bw x 256*bh px slices back into the native tiles pixel-for-pixel.
    """
    tm = (2 * ORIGIN_M) / 2**z  # tile side in metres at this zoom
    minx = -ORIGIN_M + bx * tm
    maxx = minx + bw * tm
    maxy = ORIGIN_M - by * tm
    miny = maxy - bh * tm
    return minx, miny, maxx, maxy


# ── Land mask (keep only tiles that touch land; see make_mask.sh) ────────────
def load_landmask(path: str):
    """Load the land bitmap. Returns (mask, mask_zoom) with mask[y, x] boolean.

    The PNG is 2**mask_zoom on a side; a True cell means that tile touches land.
    numpy + Pillow are imported here so the plain GET path stays stdlib-only.
    """
    import numpy as np
    from PIL import Image

    img = Image.open(path).convert("L")
    w, h = img.size
    if w != h or (w & (w - 1)) != 0:
        raise ValueError(f"landmask must be a square power-of-two, got {w}x{h}")
    mask_zoom = w.bit_length() - 1
    return np.asarray(img) > 0, mask_zoom


def derive_land(mask, mask_zoom: int, z: int):
    """OR-downsample the finest mask to zoom z: a tile is land if any finer tile
    it contains is land. Guarantees parent coverage >= child coverage, so no
    island is dropped when zooming out. z must be <= mask_zoom."""
    if z == mask_zoom:
        return mask
    f = 2 ** (mask_zoom - z)
    n = 2**z
    # (n, f, n, f) -> any over the two f axes
    return mask.reshape(n, f, n, f).any(axis=(1, 3))


# ── MBTiles store ───────────────────────────────────────────────────────────
class MBTiles:
    """Minimal MBTiles writer.

    MBTiles stores rows in the TMS scheme (y flipped), so we convert XYZ y to
    `tms_row = 2**z - 1 - y` on write. go-pmtiles reads this convention correctly.
    """

    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS tiles ("
            "zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB)"
        )
        self.conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS tile_index "
            "ON tiles (zoom_level, tile_column, tile_row)"
        )
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT)"
        )
        self.conn.commit()

    def set_metadata(self, **kv) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO metadata (name, value) VALUES (?, ?)",
            [(k, str(v)) for k, v in kv.items()],
        )
        self.conn.commit()

    def present_rows(self, z: int, x: int) -> set[int]:
        """TMS rows already stored for a given (z, x) column -- the resume check."""
        cur = self.conn.execute(
            "SELECT tile_row FROM tiles WHERE zoom_level=? AND tile_column=?", (z, x)
        )
        return {r[0] for r in cur}

    def put(self, z: int, x: int, y: int, data: bytes) -> None:
        tms_row = (2**z - 1) - y
        self.conn.execute(
            "INSERT OR IGNORE INTO tiles (zoom_level, tile_column, tile_row, tile_data) "
            "VALUES (?, ?, ?, ?)",
            (z, x, tms_row, sqlite3.Binary(data)),
        )

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()


# ── HTTP fetch with retry/backoff ───────────────────────────────────────────
@dataclass
class Fetcher:
    base_url: str
    layer: str
    matrixset: str
    retries: int = 5
    timeout: float = 30.0

    def url(self, z: int, x: int, y: int) -> str:
        # WMTS: {TileMatrix}/{TileRow}/{TileCol}; GoogleMapsCompatible origin is
        # top-left, so TileRow == XYZ y and TileCol == XYZ x (no flip in the request).
        return (
            f"{self.base_url}/{self.layer}/default/{self.matrixset}/{z}/{y}/{x}.jpg"
        )

    def get(self, z: int, x: int, y: int) -> bytes | None:
        """Fetch one tile. Returns bytes, or None if it should be skipped (404).

        Raises RuntimeError only after exhausting retries on transient errors.
        """
        req = urllib.request.Request(self.url(z, x, y), headers={"User-Agent": USER_AGENT})
        backoff = 1.0
        for attempt in range(1, self.retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None  # genuinely absent -- skip, don't retry
                # 429 / 5xx: honor Retry-After when given, else exponential backoff
                if attempt == self.retries:
                    raise RuntimeError(f"HTTP {e.code} at z{z}/{x}/{y} after {attempt} tries")
                wait = float(e.headers.get("Retry-After") or backoff)
                time.sleep(wait)
                backoff = min(backoff * 2, 60.0)
            except RETRYABLE as e:
                if attempt == self.retries:
                    raise RuntimeError(f"{e!r} at z{z}/{x}/{y} after {attempt} tries")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60.0)
        return None


# ── WMS block fetch (bulk path: one request covers a bw x bh block of tiles) ──
@dataclass
class WMSFetcher:
    """Fetches a tile-aligned block as one WMS GetMap image and slices it.

    One 2048x2048 request carries 8x8 = 64 tiles, cutting request count ~64x
    versus per-tile GETs while hitting the exact same free EOX service. Slices
    are re-encoded to JPEG (negligible loss, ~0.002 RMSE vs native).
    """

    base_url: str  # the WMS endpoint, e.g. https://tiles.maps.eox.at/wms
    layer: str
    retries: int = 5
    timeout: float = 120.0
    quality: int = 95  # slices are re-encoded once; keep basemap fidelity high

    def get_block(self, z: int, bx: int, by: int, bw: int, bh: int) -> dict:
        """Fetch a block and return {(x, y): jpeg_bytes} for its bw*bh tiles."""
        import io
        from PIL import Image

        minx, miny, maxx, maxy = block_bbox_3857(z, bx, by, bw, bh)
        url = (
            f"{self.base_url}?service=WMS&version=1.3.0&request=GetMap"
            f"&layers={self.layer}&styles=&crs=EPSG:3857"
            f"&bbox={minx},{miny},{maxx},{maxy}"
            f"&width={256 * bw}&height={256 * bh}&format=image/jpeg"
        )
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        backoff = 1.0
        img = None
        for attempt in range(1, self.retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                # Decode inside the retry loop: a truncated/corrupt body (which can
                # slip past read() without raising) retries rather than crashing.
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                break
            except RETRYABLE + (Image.UnidentifiedImageError,) as e:
                if attempt == self.retries:
                    raise RuntimeError(f"WMS {e!r} at z{z} block ({bx},{by}) after {attempt} tries")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60.0)

        out: dict = {}
        for cy in range(bh):
            for cx in range(bw):
                tile = img.crop((cx * 256, cy * 256, (cx + 1) * 256, (cy + 1) * 256))
                buf = io.BytesIO()
                tile.save(buf, "JPEG", quality=self.quality, optimize=True)
                out[(bx + cx, by + cy)] = buf.getvalue()
        return out


# ── Driver ──────────────────────────────────────────────────────────────────
_stop = False


def _handle_signal(signum, frame):  # noqa: ARG001
    global _stop
    _stop = True
    print("\n[fetch] stop requested -- finishing current tile, committing, exiting...", flush=True)


def run(args) -> int:
    bbox = tuple(args.bbox) if args.bbox else None
    total = count_tiles(args.min_zoom, args.max_zoom, bbox)
    print(
        f"[fetch] source: {args.layer} @ {args.matrixset}  z{args.min_zoom}-{args.max_zoom}  "
        f"{'global' if bbox is None else 'bbox ' + str(bbox)}",
        flush=True,
    )
    print(f"[fetch] target MBTiles: {args.mbtiles}", flush=True)
    print(f"[fetch] tiles in scope: {total:,}  rate: {args.rate} req/s", flush=True)

    mb = MBTiles(args.mbtiles)
    mb.set_metadata(
        name="sentinel-2016",
        format="jpg",
        type="baselayer",
        version="1",
        minzoom=args.min_zoom,
        maxzoom=args.max_zoom,
        bounds="-180.0,-85.0511,180.0,85.0511" if bbox is None
        else ",".join(str(v) for v in bbox),
        center="0,0,2",
        description="EOX Sentinel-2 cloudless 2016 (s2cloudless_3857), Web Mercator, z0-11.",
        attribution=(
            "Sentinel-2 cloudless 2016 by EOX IT Services GmbH "
            "(contains modified Copernicus Sentinel data 2016) &mdash; CC BY 4.0"
        ),
    )

    fetcher = Fetcher(args.base_url, args.layer, args.matrixset, args.retries, args.timeout)
    min_interval = 1.0 / args.rate if args.rate > 0 else 0.0

    done = skipped = failed = 0
    start = last_report = time.monotonic()
    next_slot = time.monotonic()

    for z in range(args.min_zoom, args.max_zoom + 1):
        x0, x1, y0, y1 = tile_bounds(z, bbox)
        for x in range(x0, x1 + 1):
            present = mb.present_rows(z, x)
            for y in range(y0, y1 + 1):
                if _stop:
                    break
                tms_row = (2**z - 1) - y
                if tms_row in present:
                    skipped += 1
                    continue

                # throttle: hold to the configured request rate
                now = time.monotonic()
                if now < next_slot:
                    time.sleep(next_slot - now)
                next_slot = time.monotonic() + min_interval

                try:
                    data = fetcher.get(z, x, y)
                except RuntimeError as e:
                    failed += 1
                    print(f"[fetch] FAIL {e}", file=sys.stderr, flush=True)
                    continue
                if data is None:
                    # 404 -- not stored, will be retried on a later run if it reappears
                    print(f"[fetch] 404 z{z}/{x}/{y} (skipped)", file=sys.stderr, flush=True)
                    continue
                mb.put(z, x, y, data)
                done += 1

                if done % 500 == 0:
                    mb.commit()
                now = time.monotonic()
                if now - last_report >= 10.0:
                    rate = done / (now - start) if now > start else 0.0
                    remaining = total - skipped - done
                    eta = remaining / rate if rate > 0 else float("inf")
                    print(
                        f"[fetch] z{z} done={done:,} skipped={skipped:,} failed={failed} "
                        f"{rate:.1f} tiles/s  eta~{eta/3600:.1f}h",
                        flush=True,
                    )
                    last_report = now
            mb.commit()
            if _stop:
                break
        if _stop:
            break

    mb.close()
    elapsed = time.monotonic() - start
    print(
        f"[fetch] stopped. fetched={done:,} skipped(existing)={skipped:,} failed={failed} "
        f"in {elapsed/60:.1f} min",
        flush=True,
    )
    if _stop:
        print("[fetch] interrupted -- re-run the same command to resume.", flush=True)
        return 130
    if failed:
        print(f"[fetch] {failed} tiles failed -- re-run to retry the gaps.", flush=True)
        return 1
    print("[fetch] complete. Next: pmtiles convert (see sentinel-2016/Makefile).", flush=True)
    return 0


def run_wms(args) -> int:
    """Land-only bulk fetch via WMS block requests.

    For each zoom, walk the tile grid in bw x bh blocks. Skip any block with no
    land. For a block with land, fetch all its tiles in one WMS GetMap and keep
    only the land tiles; a block with just a few land tiles (a lone island)
    falls back to per-tile GETs instead of pulling a whole 2048px image. The
    MBTiles file remains the resume store.
    """
    import numpy as np

    bbox = tuple(args.bbox) if args.bbox else None
    mask, mask_zoom = load_landmask(args.landmask)
    if args.max_zoom > mask_zoom:
        print(
            f"[fetch] ERROR: --max-zoom {args.max_zoom} exceeds landmask zoom {mask_zoom} "
            f"({args.landmask}). Regenerate the mask at >= max-zoom.",
            file=sys.stderr,
        )
        return 2

    # Per-zoom land arrays (index [y, x]), clipped to --bbox if given.
    land_by_z = {}
    for z in range(args.min_zoom, args.max_zoom + 1):
        land = derive_land(mask, mask_zoom, z).copy()
        if bbox is not None:
            x0, x1, y0, y1 = tile_bounds(z, bbox)
            clip = np.zeros_like(land)
            clip[y0 : y1 + 1, x0 : x1 + 1] = True
            land &= clip
        land_by_z[z] = land
    total = int(sum(int(a.sum()) for a in land_by_z.values()))

    print(
        f"[fetch] WMS bulk, land-only.  source: {args.layer}  z{args.min_zoom}-{args.max_zoom}  "
        f"block={args.block}  {'global' if bbox is None else 'bbox ' + str(bbox)}",
        flush=True,
    )
    print(f"[fetch] landmask: {args.landmask} (zoom {mask_zoom})", flush=True)
    print(f"[fetch] target MBTiles: {args.mbtiles}", flush=True)
    print(f"[fetch] land tiles in scope: {total:,}  rate: {args.rate} req/s", flush=True)

    mb = MBTiles(args.mbtiles)
    mb.set_metadata(
        name="sentinel-2016",
        format="jpg",
        type="baselayer",
        version="1",
        minzoom=args.min_zoom,
        maxzoom=args.max_zoom,
        bounds="-180.0,-85.0511,180.0,85.0511",
        center="0,0,2",
        description=(
            "EOX Sentinel-2 cloudless 2016 (s2cloudless_3857), Web Mercator, "
            f"z{args.min_zoom}-{args.max_zoom}, land-only (OSM land polygons mask)."
        ),
        attribution=(
            "Sentinel-2 cloudless 2016 by EOX IT Services GmbH "
            "(contains modified Copernicus Sentinel data 2016) &mdash; CC BY 4.0"
        ),
    )

    wms = WMSFetcher(args.wms_url, args.layer, args.retries, args.timeout)
    getter = Fetcher(args.base_url, args.layer, args.matrixset, args.retries, args.timeout)
    min_interval = 1.0 / args.rate if args.rate > 0 else 0.0

    done = skipped = failed = wms_reqs = get_reqs = 0
    start = last_report = time.monotonic()
    next_slot = time.monotonic()

    def throttle():
        nonlocal next_slot
        now = time.monotonic()
        if now < next_slot:
            time.sleep(next_slot - now)
        next_slot = time.monotonic() + min_interval

    for z in range(args.min_zoom, args.max_zoom + 1):
        land = land_by_z[z]
        n = 2**z
        block = min(args.block, n)
        for by in range(0, n, block):
            if _stop:
                break
            bh = min(block, n - by)
            for bx in range(0, n, block):
                if _stop:
                    break
                bw = min(block, n - bx)
                sub = land[by : by + bh, bx : bx + bw]
                if not sub.any():
                    continue  # pure-ocean block: no request at all

                # Resume: drop tiles already stored (query present rows per column).
                present = set()
                for col in range(bx, bx + bw):
                    for tms in mb.present_rows(z, col):
                        present.add((col, (2**z - 1) - tms))
                ys, xs = np.where(sub)
                todo = [
                    (bx + int(cx), by + int(cy))
                    for cy, cx in zip(ys, xs)
                    if (bx + int(cx), by + int(cy)) not in present
                ]
                skipped += int(sub.sum()) - len(todo)
                if not todo:
                    continue

                try:
                    if len(todo) <= args.sparse_threshold:
                        # Sparse block (e.g. a lone island): per-tile GET is cheaper
                        # than pulling a whole block image for a couple of tiles.
                        for x, y in todo:
                            if _stop:
                                break
                            throttle()
                            data = getter.get(z, x, y)
                            get_reqs += 1
                            if data is None:
                                print(f"[fetch] 404 z{z}/{x}/{y}", file=sys.stderr, flush=True)
                                continue
                            mb.put(z, x, y, data)
                            done += 1
                    else:
                        throttle()
                        tiles = wms.get_block(z, bx, by, bw, bh)
                        wms_reqs += 1
                        for x, y in todo:
                            mb.put(z, x, y, tiles[(x, y)])
                            done += 1
                except RuntimeError as e:
                    failed += len(todo)
                    print(f"[fetch] FAIL {e}", file=sys.stderr, flush=True)
                    continue

                mb.commit()
                now = time.monotonic()
                if now - last_report >= 10.0:
                    rate = done / (now - start) if now > start else 0.0
                    remaining = total - skipped - done
                    eta = remaining / rate if rate > 0 else float("inf")
                    print(
                        f"[fetch] z{z} stored={done:,} skipped={skipped:,} failed={failed} "
                        f"wms={wms_reqs} get={get_reqs} {rate:.0f} tiles/s eta~{eta/3600:.1f}h",
                        flush=True,
                    )
                    last_report = now
            if _stop:
                break
        if _stop:
            break

    mb.close()
    elapsed = time.monotonic() - start
    print(
        f"[fetch] stopped. stored={done:,} skipped(existing)={skipped:,} failed={failed} "
        f"wms_reqs={wms_reqs} get_reqs={get_reqs} in {elapsed/60:.1f} min",
        flush=True,
    )
    if _stop:
        print("[fetch] interrupted -- re-run the same command to resume.", flush=True)
        return 130
    if failed:
        print(f"[fetch] {failed} tiles failed -- re-run to retry the gaps.", flush=True)
        return 1
    print("[fetch] complete. Next: pmtiles convert (see sentinel-2016/Makefile).", flush=True)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Resumable EOX s2cloudless-2016 -> MBTiles fetcher.")
    p.add_argument("--mbtiles", default=DEFAULT_MBTILES, help="output MBTiles path")
    p.add_argument("--min-zoom", type=int, default=0)
    p.add_argument("--max-zoom", type=int, default=11)
    p.add_argument("--rate", type=float, default=5.0, help="max requests per second")
    p.add_argument(
        "--bbox", type=float, nargs=4, metavar=("MIN_LON", "MIN_LAT", "MAX_LON", "MAX_LAT"),
        default=None, help="restrict to a lon/lat bbox (default: whole globe)",
    )
    p.add_argument("--layer", default=DEFAULT_LAYER)
    p.add_argument("--matrixset", default=DEFAULT_MATRIXSET)
    p.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p.add_argument("--retries", type=int, default=5)
    p.add_argument("--timeout", type=float, default=30.0)
    # WMS bulk + land-mask mode (needs Pillow + numpy; see run_wms / make_mask.sh).
    p.add_argument(
        "--wms", action="store_true",
        help="bulk land-only fetch via WMS block requests (requires --landmask)",
    )
    p.add_argument("--wms-url", default=DEFAULT_WMS_URL, help="WMS GetMap endpoint")
    p.add_argument("--landmask", default=None, help="land bitmap PNG from make_mask.sh")
    p.add_argument(
        "--block", type=int, default=8,
        help="block side in tiles for WMS mode (8 -> 2048px/request = 64 tiles)",
    )
    p.add_argument(
        "--sparse-threshold", type=int, default=3,
        help="WMS mode: blocks with <= this many land tiles use per-tile GETs instead",
    )
    args = p.parse_args(argv)

    if args.min_zoom < 0 or args.max_zoom < args.min_zoom:
        p.error("require 0 <= --min-zoom <= --max-zoom")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    if args.wms:
        if not args.landmask:
            p.error("--wms requires --landmask (generate it with make_mask.sh)")
        return run_wms(args)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
