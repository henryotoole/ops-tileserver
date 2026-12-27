# Toolbox image for the generation pipelines: tilemaker (vector tiles from OSM),
# osmium (OSM slicing/filtering), gdal (geospatial), pmtiles (go-pmtiles).
# Built once; invoked via ephemeral `docker run` for each generation step, so
# nothing but the serving stack stays resident. Local-only — not pushed anywhere.
FROM debian:bookworm-slim

ARG TILEMAKER_VERSION=v3.2.0
ARG PMTILES_VERSION=1.31.2

# Build + runtime deps (kept in the image; it's built once and used locally).
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git build-essential pkg-config \
      libboost-dev libboost-filesystem-dev libboost-program-options-dev \
      libboost-system-dev libboost-iostreams-dev \
      lua5.3 liblua5.3-dev \
      libshp-dev libsqlite3-dev zlib1g-dev rapidjson-dev \
      osmium-tool gdal-bin \
 && rm -rf /var/lib/apt/lists/*

# Compile tilemaker from source (pinned version).
RUN git clone --depth 1 --branch ${TILEMAKER_VERSION} \
      https://github.com/systemed/tilemaker.git /src \
 && cd /src \
 && make -j"$(nproc)" \
 && make install \
 && strip /usr/local/bin/tilemaker \
 && cd / && rm -rf /src

# go-pmtiles (mbtiles->pmtiles conversion, inspection).
RUN curl -fsSL -o /tmp/p.tgz \
      "https://github.com/protomaps/go-pmtiles/releases/download/v${PMTILES_VERSION}/go-pmtiles_${PMTILES_VERSION}_Linux_x86_64.tar.gz" \
 && tar -xzf /tmp/p.tgz -C /usr/local/bin pmtiles \
 && rm /tmp/p.tgz

WORKDIR /work
