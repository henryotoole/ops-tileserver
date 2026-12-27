# tools/ — toolbox image

A single container image bundling the CLI tools the pipelines need: `tilemaker`, `gdal`,
`osmium`, and `pmtiles` (go-pmtiles). Generation steps run as ephemeral `docker run`
invocations of this image (wrapped by each pipeline's Makefile), so nothing but the serving
stack stays resident. Build once; rebuild only when a tool version changes.
