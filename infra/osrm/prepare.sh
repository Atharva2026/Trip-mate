#!/usr/bin/env sh
# Download an OpenStreetMap extract and preprocess it for OSRM (car profile, MLD).
#
#   ./infra/osrm/prepare.sh                                   # southern India (default)
#   REGION_URL=https://download.geofabrik.de/asia/india/western-zone-latest.osm.pbf ./infra/osrm/prepare.sh
#
# Needs Docker. Southern India is about 400 MB to download and needs ~8 GB of RAM to process.
set -eu
REGION_URL="${REGION_URL:-https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf}"
IMAGE="ghcr.io/project-osrm/osrm-backend:v5.27.1"
DIR="$(cd "$(dirname "$0")" && pwd)/data"
mkdir -p "$DIR"

if [ ! -f "$DIR/region.osm.pbf" ]; then
  echo "Downloading $REGION_URL"
  curl -fL --retry 3 -o "$DIR/region.osm.pbf.part" "$REGION_URL"
  mv "$DIR/region.osm.pbf.part" "$DIR/region.osm.pbf"
fi

docker run --rm -t -v "$DIR:/data" "$IMAGE" osrm-extract -p /opt/car.lua /data/region.osm.pbf
docker run --rm -t -v "$DIR:/data" "$IMAGE" osrm-partition /data/region.osrm
docker run --rm -t -v "$DIR:/data" "$IMAGE" osrm-customize /data/region.osrm
echo "Done. Start everything with: docker compose -f infra/docker-compose.yml up --build"
