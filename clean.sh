#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/nonroot/extdir/gg/git/app_dev_harness"
DO_ANDROID=0

usage() {
  echo "Usage: $0 --android"
  echo "  --android  Full cleanup of Android build outputs and native CMake cache"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --android)
      DO_ANDROID=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1"
      usage
      exit 1
      ;;
  esac
done

if [[ "$DO_ANDROID" -ne 1 ]]; then
  usage
  exit 1
fi

rm_path() {
  local p="$1"
  if [[ -e "$p" || -L "$p" ]]; then
    echo "[clean] rm -rf $p"
    rm -rf "$p"
  else
    echo "[clean] skip (missing): $p"
  fi
}

echo "[clean] Full Android build cleanup under $ROOT"

# Stale AGP CMake configure cache (hardcodes cmake/ninja paths). Delete first so
# a later gradlew clean cannot try to exec a missing ninja.
rm_path "$ROOT/android/app/.cxx"

rm_path "$ROOT/android/app/build"
rm_path "$ROOT/android/build"
rm_path "$ROOT/android/.gradle"
rm_path "$ROOT/android/.kotlin"
rm_path "$ROOT/android/app/.kotlin"
rm_path "$ROOT/build/bin/android"

# Autolinked native module Android build dirs / .cxx caches
while IFS= read -r -d '' dir; do
  rm_path "$dir"
done < <(
  find "$ROOT/node_modules" \
    \( -path '*/android/build' -o -path '*/android/.cxx' -o -path '*/platforms/android/build' \) \
    -type d -print0 2>/dev/null || true
)

echo "[clean] Android cleanup done."
