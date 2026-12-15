#!/bin/sh
# Start the Studio in the container. Downloads made while running (such as background removal's model) go to the data volume,
# so they survive redeploys; the Kokoro voice model baked into the image is linked in, so it is never downloaded again.
set -e
hub="${HF_HOME:-/data/cache/hf}/hub"
mkdir -p "$hub"
for model in /opt/models/hf/hub/models--*; do
    [ -e "$model" ] || continue
    [ -e "$hub/$(basename "$model")" ] || ln -s "$model" "$hub/$(basename "$model")"
done
exec html2mp4-studio "$@"
