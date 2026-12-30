#!/bin/sh
# Rasterize OSM land polygons into a single land/ocean bitmap aligned to the
# Web Mercator XYZ tile grid, for fetch.py to drive land-only fetching.
#
# Runs INSIDE the tools image (needs gdal). Pure gdal CLI -- no numpy/PIL here.
#
#   docker run --rm -v <data>:/data ops-tileserver/tools:latest \
#       sh /mask/make_mask.sh <zmax>
#
# Output: /data/sources/sentinel-2016/landmask/landmask_z<zmax>.png
#   8-bit, width = height = 2**zmax, pixel (col=x, row=y): 255 = tile touches
#   land, 0 = pure ocean. fetch.py OR-downsamples it for every zoom <= zmax.
#
# Why ALL_TOUCHED (-at): a cell is burned if a polygon touches it *at all*, so an
# island smaller than a tile still marks its tile. This is what guarantees "every
# island on Earth" is kept -- provided the source is the COMPLETE OSM land
# polygons (the simplified builds drop small islands; do not use those).
set -eu

ZMAX="${1:?usage: make_mask.sh <zmax>}"
DIR=/data/sources/sentinel-2016/landmask
# Full EPSG:3857 world extent (the Web Mercator square); origin top-left.
O=20037508.342789
N=$(( 1 << ZMAX ))   # tiles per side at zmax

SHP="$DIR/land-polygons-complete-3857/land_polygons.shp"
[ -f "$SHP" ] || { echo "missing $SHP -- run 'make mask-fetch' first" >&2; exit 1; }

echo "[mask] rasterizing $SHP -> ${N}x${N} (ALL_TOUCHED) ..."
# -init 0 ocean, -burn 255 land, Byte, exact world extent, exact tile-grid size.
gdal_rasterize -q -at -burn 255 -init 0 -ot Byte \
  -ts "$N" "$N" -te "-$O" "-$O" "$O" "$O" \
  "$SHP" "$DIR/landmask_z${ZMAX}.tif"

# PNG for host-side (PIL) consumption; drop the intermediate GeoTIFF.
gdal_translate -q -of PNG "$DIR/landmask_z${ZMAX}.tif" "$DIR/landmask_z${ZMAX}.png"
rm -f "$DIR/landmask_z${ZMAX}.tif" "$DIR/landmask_z${ZMAX}.png.aux.xml"
echo "[mask] wrote $DIR/landmask_z${ZMAX}.png"
