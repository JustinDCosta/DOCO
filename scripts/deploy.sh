#!/usr/bin/env bash
# Check the disks are there, then build and start DOCO.
# First install only: ./scripts/deploy.sh --init creates and marks the folders.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Copy .env.example to .env and fill it in first."; exit 1; }
init=${1:-}

value() { grep -E "^$1=" .env | head -1 | cut -d= -f2-; }

# Done through Docker so it works without sudo. Every folder carries a marker
# file, so an unmounted disk (an empty folder) is never mistaken for the real one.
# Only --init creates markers. The one exception: a library that already holds a
# database is clearly real, and gets its marker when upgrading.
prepare() {
  local dir=$1 kind=$2 parent name
  parent=$(dirname "$dir")
  name=$(basename "$dir")
  docker run --rm --mount "type=bind,src=$parent,dst=/p" alpine sh -c '
    d="/p/$0"
    if [ "$2" = --init ]; then
      mkdir -p "$d" && touch "$d/.doco-volume" && { chown 1000:1000 "$d" 2>/dev/null || true; }
    elif [ ! -f "$d/.doco-volume" ]; then
      [ "$1" = library ] && [ -f "$d/doco.db" ] && touch "$d/.doco-volume"
    fi' "$name" "$kind" "$init"
}

library=$(value DOCO_LIBRARY)
prepare "$library" library || {
  echo "No library at $library. Is its disk mounted? For a new install use --init."
  exit 1
}
for key in DOCO_MIRROR_A DOCO_MIRROR_B; do
  dir=$(value "$key")
  prepare "$dir" mirror || echo "Warning: the backup folder $dir is not available. Nothing is copied there."
done

docker compose up -d --build
docker compose ps
