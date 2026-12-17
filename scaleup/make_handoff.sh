#!/bin/sh
# Pack what a server needs to resume the scale-up: the study repository (code, pilots, protocol) and
# scaleup/data (finished repositories, frozen tips, deferred list), plus the read-only GitHub response cache.
# Clones, blobs, jars and tree analyses are NOT packed; the server rebuilds them. No credentials are included.
# Usage: sh scaleup/make_handoff.sh   (run from anywhere; writes scaleup_handoff.tar.gz next to the study repository)
set -e
cd "$(dirname "$0")/.."
ROOT=$(pwd); OUT="$(dirname "$ROOT")/scaleup_handoff.tar.gz"
NAME=$(basename "$ROOT")
cd ..
tar -czf "$OUT" \
  --exclude="$NAME/scaleup/.cache/repos" --exclude="$NAME/scaleup/.cache/m2" --exclude="$NAME/scaleup/.cache/trees" \
  --exclude="$NAME/scaleup/.cache/scope" --exclude="$NAME/scaleup/.cache/deps" --exclude="$NAME/scaleup/.cache/tmp*" \
  --exclude="$NAME/scaleup/.cache/cls" --exclude="*/__pycache__" --exclude="*.DS_Store" \
  "$NAME"
ls -lh "$OUT"
echo "Copy $OUT to the server, then: tar -xzf scaleup_handoff.tar.gz && sh $NAME/scaleup/server_resume.sh"
