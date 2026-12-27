# go-pmtiles — serves PMTiles archives as /{name}/{z}/{x}/{y} (+ TileJSON) by
# range-reading each single .pmtiles file (nothing is unpacked to disk).
# Version pinned to the release verified at authoring time.
FROM alpine:3.20

ARG PMTILES_VERSION=1.31.2
ARG PMTILES_ARCH=x86_64

RUN apk add --no-cache ca-certificates \
 && apk add --no-cache --virtual .fetch curl \
 && curl -fsSL -o /tmp/go-pmtiles.tgz \
      "https://github.com/protomaps/go-pmtiles/releases/download/v${PMTILES_VERSION}/go-pmtiles_${PMTILES_VERSION}_Linux_${PMTILES_ARCH}.tar.gz" \
 && tar -xzf /tmp/go-pmtiles.tgz -C /usr/local/bin pmtiles \
 && rm /tmp/go-pmtiles.tgz \
 && apk del .fetch

EXPOSE 8080
ENTRYPOINT ["pmtiles"]
