#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dest="${XDG_DATA_HOME:-$HOME/.local/share}/graphite-icons"
mkdir -p "$dest/curated" "$HOME/.local/bin"
if [[ "$PWD" != "$dest" ]]; then
  cp *.py aliases.json LICENSE.umbra graphite-icons "$dest/"
  cp curated/*.svg "$dest/curated/"
fi
ln -sfn "$dest/graphite-icons" "$HOME/.local/bin/graphite-icons"
exec "$dest/graphite-icons" install "$@"
