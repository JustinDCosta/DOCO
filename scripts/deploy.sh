#!/usr/bin/env bash
# Create the folders, mark the backup disks, build and start DOCO.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Copy .env.example to .env and fill it in first."; exit 1; }

value() { grep -E "^$1=" .env | head -1 | cut -d= -f2-; }

# Done through Docker so it works without sudo. The parent folder must already
# exist: if a disk isn't mounted we want to stop, not write to the system drive.
prepare() {
  local dir=$1 marker=$2 parent name
  parent=$(dirname "$dir")
  name=$(basename "$dir")
  docker run --rm --mount "type=bind,src=$parent,dst=/p" alpine sh -c '
    mkdir -p "/p/$0"
    chown 1000:1000 "/p/$0" 2>/dev/null || true
    if [ -n "$1" ]; then touch "/p/$0/$1"; fi' "$name" "$marker"
}

prepare "$(value DOCO_LIBRARY)" ""
prepare "$(value DOCO_MIRROR_A)" .doco-volume
prepare "$(value DOCO_MIRROR_B)" .doco-volume

docker compose up -d --build
docker compose ps
