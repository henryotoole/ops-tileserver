"""Unit tests for fetch.py tile math and the MBTiles store.

Pure, offline tests -- no network. Run with: python3 -m unittest -v
(from the sentinel-2016/ directory, or: python3 -m unittest sentinel-2016.test_fetch).
"""

import os
import sqlite3
import tempfile
import unittest

import fetch


class TestTileMath(unittest.TestCase):
    def test_lonlat_center(self):
        # Null Island at z1 falls in the SE quadrant tile (1, 1).
        self.assertEqual(fetch.lonlat_to_tile(0.0, 0.0, 1), (1, 1))

    def test_lonlat_nw_corner(self):
        # Far NW maps to tile (0, 0) at any zoom.
        self.assertEqual(fetch.lonlat_to_tile(-179.9, 85.0, 3), (0, 0))

    def test_lonlat_clamps_latitude(self):
        # Beyond the Web Mercator limit still yields an in-range tile.
        x, y = fetch.lonlat_to_tile(0.0, 89.9, 4)
        self.assertTrue(0 <= x < 2**4 and 0 <= y < 2**4)

    def test_tile_bounds_global(self):
        self.assertEqual(fetch.tile_bounds(2, None), (0, 3, 0, 3))

    def test_tile_bounds_bbox_is_subset(self):
        x0, x1, y0, y1 = fetch.tile_bounds(6, (-125.0, 24.0, -66.0, 50.0))  # CONUS-ish
        n = 2**6
        self.assertTrue(0 <= x0 <= x1 < n)
        self.assertTrue(0 <= y0 <= y1 < n)
        # western-US longitudes sit in the left half of the grid
        self.assertLess(x1, n // 2)

    def test_count_tiles_global_z0_3(self):
        # 1 + 4 + 16 + 64
        self.assertEqual(fetch.count_tiles(0, 3, None), 85)

    def test_count_tiles_single_level(self):
        self.assertEqual(fetch.count_tiles(11, 11, None), 4**11)


class TestUrl(unittest.TestCase):
    def test_url_uses_wmts_row_col_order(self):
        f = fetch.Fetcher(fetch.DEFAULT_BASE_URL, fetch.DEFAULT_LAYER, fetch.DEFAULT_MATRIXSET)
        # {z}/{TileRow=y}/{TileCol=x}
        self.assertEqual(
            f.url(5, 9, 7),
            "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/"
            "GoogleMapsCompatible/5/7/9.jpg",
        )


class TestMBTiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "t.mbtiles")

    def test_put_flips_row_to_tms_and_resume_sees_it(self):
        mb = fetch.MBTiles(self.path)
        z, x, y = 3, 2, 1
        mb.put(z, x, y, b"\xff\xd8jpeg")
        mb.commit()
        # Stored row must be TMS-flipped: 2**z - 1 - y
        rows = list(mb.conn.execute(
            "SELECT tile_row FROM tiles WHERE zoom_level=? AND tile_column=?", (z, x)))
        self.assertEqual(rows, [((2**z - 1) - y,)])
        # present_rows reports the TMS row, which the driver checks against the same flip
        self.assertIn((2**z - 1) - y, mb.present_rows(z, x))
        mb.close()

    def test_put_is_idempotent(self):
        mb = fetch.MBTiles(self.path)
        mb.put(4, 0, 0, b"a")
        mb.put(4, 0, 0, b"b")  # INSERT OR IGNORE -> first write wins, no dup
        mb.commit()
        n = list(mb.conn.execute("SELECT COUNT(*) FROM tiles"))[0][0]
        self.assertEqual(n, 1)
        mb.close()

    def test_metadata_roundtrip(self):
        mb = fetch.MBTiles(self.path)
        mb.set_metadata(name="sentinel-2016", format="jpg", minzoom=0, maxzoom=11)
        mb.close()
        conn = sqlite3.connect(self.path)
        md = dict(conn.execute("SELECT name, value FROM metadata"))
        self.assertEqual(md["name"], "sentinel-2016")
        self.assertEqual(md["format"], "jpg")
        self.assertEqual(md["maxzoom"], "11")
        conn.close()


class TestBlockBbox(unittest.TestCase):
    def test_full_world_block_at_z0(self):
        minx, miny, maxx, maxy = fetch.block_bbox_3857(0, 0, 0, 1, 1)
        self.assertAlmostEqual(minx, -fetch.ORIGIN_M, places=3)
        self.assertAlmostEqual(maxy, fetch.ORIGIN_M, places=3)
        self.assertAlmostEqual(maxx, fetch.ORIGIN_M, places=3)
        self.assertAlmostEqual(miny, -fetch.ORIGIN_M, places=3)

    def test_nw_quadrant_at_z1(self):
        # Tile (0,0) at z1 is the NW quadrant: x in [-O,0], y in [0,+O].
        minx, miny, maxx, maxy = fetch.block_bbox_3857(1, 0, 0, 1, 1)
        self.assertAlmostEqual(minx, -fetch.ORIGIN_M, places=3)
        self.assertAlmostEqual(maxx, 0.0, places=3)
        self.assertAlmostEqual(miny, 0.0, places=3)
        self.assertAlmostEqual(maxy, fetch.ORIGIN_M, places=3)


class TestLandMask(unittest.TestCase):
    def test_derive_land_preserves_a_lone_island(self):
        import numpy as np
        # 8x8 finest mask (zoom 3) with a single land tile at (x=5, y=2).
        m = np.zeros((8, 8), dtype=bool)
        m[2, 5] = True
        # It must still be land at every coarser zoom -- the "all islands" guarantee.
        self.assertTrue(fetch.derive_land(m, 3, 2)[1, 2])  # z2: (x=2,y=1)
        self.assertTrue(fetch.derive_land(m, 3, 1)[0, 1])  # z1: (x=1,y=0)
        self.assertTrue(bool(fetch.derive_land(m, 3, 0)[0, 0]))  # z0: whole world
        # And a coarser level never invents land where none rolls up.
        self.assertFalse(fetch.derive_land(m, 3, 1)[1, 0])

    def test_derive_land_identity_at_mask_zoom(self):
        import numpy as np
        m = np.zeros((4, 4), dtype=bool)
        m[0, 0] = True
        self.assertIs(fetch.derive_land(m, 2, 2), m)

    def test_load_landmask_roundtrip(self):
        import tempfile, os
        from PIL import Image
        import numpy as np
        d = tempfile.mkdtemp()
        p = os.path.join(d, "m.png")
        arr = np.zeros((4, 4), dtype="uint8")
        arr[1, 3] = 255
        Image.fromarray(arr, mode="L").save(p)
        mask, zoom = fetch.load_landmask(p)
        self.assertEqual(zoom, 2)
        self.assertEqual(mask.shape, (4, 4))
        self.assertTrue(mask[1, 3])
        self.assertFalse(mask[0, 0])

    def test_load_landmask_rejects_non_power_of_two(self):
        import tempfile, os
        from PIL import Image
        d = tempfile.mkdtemp()
        p = os.path.join(d, "bad.png")
        Image.new("L", (3, 3)).save(p)
        with self.assertRaises(ValueError):
            fetch.load_landmask(p)


class TestRetry(unittest.TestCase):
    """Regression: a truncated response (http.client.IncompleteRead) must be
    retried, not crash the run. IncompleteRead is an HTTPException, not an
    OSError, so it has to be caught explicitly -- it once killed a full run."""

    def _fetcher(self, retries):
        return fetch.Fetcher(
            fetch.DEFAULT_BASE_URL, fetch.DEFAULT_LAYER, fetch.DEFAULT_MATRIXSET, retries=retries
        )

    def test_retries_on_incomplete_read_then_succeeds(self):
        import http.client
        from unittest import mock

        class ReadFails:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): raise http.client.IncompleteRead(b"partial", 100)

        class ReadOk:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"JPEGDATA"

        seq = [ReadFails(), ReadOk()]
        with mock.patch.object(fetch.urllib.request, "urlopen", lambda *a, **k: seq.pop(0)), \
             mock.patch.object(fetch.time, "sleep", lambda *_: None):
            self.assertEqual(self._fetcher(3).get(5, 1, 1), b"JPEGDATA")
        self.assertEqual(seq, [])  # both responses consumed

    def test_persistent_incomplete_read_raises_runtimeerror(self):
        import http.client
        from unittest import mock

        class AlwaysFails:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): raise http.client.IncompleteRead(b"x", 5)

        with mock.patch.object(fetch.urllib.request, "urlopen", lambda *a, **k: AlwaysFails()), \
             mock.patch.object(fetch.time, "sleep", lambda *_: None):
            with self.assertRaises(RuntimeError):
                self._fetcher(2).get(5, 1, 1)


if __name__ == "__main__":
    unittest.main()
