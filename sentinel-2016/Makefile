# sentinel-2016 raster pipeline: land-only mirror of EOX s2cloudless-2016 (z0-10)
# via WMS block requests, packed to PMTiles. See ../docs/sentinel-2016.md.
#
# One-time mask setup (needed for the land-only fetch):
#   make mask-fetch     # download OSM land polygons (~958 MB) -> data/sources/...
#   make mask           # rasterize them to a tile-grid land bitmap (gdal, in tools image)
#
# Then the pipeline:
#   make fetch          # WMS land-only pull -> data/sources/sentinel-2016/sentinel-2016.mbtiles
#   make convert        # pmtiles convert    -> data/tiles/sentinel-2016.pmtiles
#   make serve          # recreate the tile server to serve the new file
#   make all            # fetch + convert
#   make test           # offline unit tests
#
# Overridable: ZMAX (default 10), RATE (req/s, default 5), BBOX ("minlon minlat maxlon maxlat").
# NOTE: the land mask is built at ZMAX; change ZMAX -> re-run `make mask`.
# Works regardless of CWD -- paths are resolved against the repo root.

REPO     := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
DATA     := $(realpath $(REPO)/data)
TOOLS    := ops-tileserver/tools:latest
HERE     := $(REPO)/sentinel-2016
MASKDIR  := $(DATA)/sources/sentinel-2016/landmask
MBTILES  := $(DATA)/sources/sentinel-2016/sentinel-2016.mbtiles
PMTILES  := $(DATA)/tiles/sentinel-2016.pmtiles
LANDURL  := https://osmdata.openstreetmap.de/download/land-polygons-complete-3857.zip

ZMAX ?= 10
RATE ?= 5
BBOX ?=
BBOX_ARG := $(if $(strip $(BBOX)),--bbox $(BBOX),)
LANDMASK := $(MASKDIR)/landmask_z$(ZMAX).png

.PHONY: mask-fetch mask fetch convert serve all test

# One-time: pull the COMPLETE OSM land polygons (every island; the simplified
# builds drop small ones -- do not substitute them).
mask-fetch:
	@mkdir -p $(MASKDIR)
	curl -fL -A "ops-tileserver/1.0 (+https://theroot.tech)" \
	  -o "$(MASKDIR)/land-polygons-complete-3857.zip" "$(LANDURL)"
	cd "$(MASKDIR)" && unzip -o -q land-polygons-complete-3857.zip

# Rasterize the land polygons to a tile-grid bitmap at ZMAX (gdal, in tools image).
mask:
	docker run --rm --user "$$(id -u):$$(id -g)" \
	  -v "$(DATA):/data" -v "$(HERE):/mask:ro" $(TOOLS) \
	  sh /mask/make_mask.sh $(ZMAX)

# Land-only bulk fetch. Resumable -- safe to Ctrl-C and re-run.
fetch:
	@test -f "$(LANDMASK)" || { echo "missing $(LANDMASK) -- run 'make mask-fetch' then 'make mask'"; exit 1; }
	@mkdir -p $(dir $(MBTILES))
	python3 $(HERE)/fetch.py --wms --landmask "$(LANDMASK)" \
	  --mbtiles "$(MBTILES)" --max-zoom $(ZMAX) --rate $(RATE) $(BBOX_ARG)

convert:
	docker run --rm --user "$$(id -u):$$(id -g)" -v "$(DATA):/data" $(TOOLS) \
	  pmtiles convert /data/sources/sentinel-2016/sentinel-2016.mbtiles \
	                  /data/tiles/sentinel-2016.pmtiles
	@echo "wrote $(PMTILES)"

serve:
	docker compose -f $(REPO)/serve/docker-compose.yml up -d --force-recreate pmtiles-serve

all: fetch convert

test:
	cd $(HERE) && python3 -m unittest -v
