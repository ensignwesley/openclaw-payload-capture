#!/usr/bin/env bash
set -euo pipefail
base=$1
version=$2
here=$(cd -- "$(dirname -- "$0")" && pwd)
case "$version" in 2026.12.8) manifest=$here/runtime;;2026.10.33) manifest=$here/runtime-old;;*)exit 2;;esac
mkdir -p "$base/runtime" "$base/install-home" "$base/npm-cache"
cp "$manifest/package.json" "$manifest/package-lock.json" "$base/runtime/"
: > "$base/install-user.npmrc";: > "$base/install-global.npmrc"
node=$(command -v node);npm=$(command -v npm)
cd "$base/runtime"
export HOME="$base/install-home" NPM_CONFIG_USERCONFIG="$base/install-user.npmrc" NPM_CONFIG_GLOBALCONFIG="$base/install-global.npmrc" NPM_CONFIG_CACHE="$base/npm-cache"
env -i HOME="$HOME" PATH="$(dirname "$node"):$(dirname "$npm"):/usr/bin:/bin" LANG=C.UTF-8 TZ=UTC NPM_CONFIG_USERCONFIG="$NPM_CONFIG_USERCONFIG" NPM_CONFIG_GLOBALCONFIG="$NPM_CONFIG_GLOBALCONFIG" NPM_CONFIG_CACHE="$NPM_CONFIG_CACHE" "$npm" view openclaw dist-tags --json > "$base/published-dist-tags.json"
env -i HOME="$HOME" PATH="$(dirname "$node"):$(dirname "$npm"):/usr/bin:/bin" LANG=C.UTF-8 TZ=UTC NPM_CONFIG_USERCONFIG="$NPM_CONFIG_USERCONFIG" NPM_CONFIG_GLOBALCONFIG="$NPM_CONFIG_GLOBALCONFIG" NPM_CONFIG_CACHE="$NPM_CONFIG_CACHE" "$npm" ci --ignore-scripts --no-audit --no-fund > "$base/npm-ci.stdout" 2> "$base/npm-ci.stderr"
