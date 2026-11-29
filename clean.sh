#!/usr/bin/env bash
set -euo pipefail

<<<<<<< HEAD
ROOT="/home/nonroot/extdir/gg/git/helloworld"
=======
ROOT="/home/nonroot/extdir/gg/git/app_dev_harness"
>>>>>>> dev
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
    --ios)
      DO_IOS=1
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


# No command-line parameter leaves both flags unset.
# Darwin selects the same flag --ios sets.
# Any other OS selects the same flag --android sets.

if [[ "$DO_ANDROID" -eq 0 && "$DO_IOS" -eq 0 ]]; then
  case "$(uname -s)" in
    Darwin)
      DO_IOS=1
      ;;
    *)
      DO_ANDROID=1
      ;;
  esac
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

if [[ "$DO_ANDROID" -eq 1 ]]; then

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


fi

if [[ "$DO_IOS" -eq 1 ]]; then

  # Remove the iOS outputs this repo's build writes.
  # derived-ios is the xcodebuild derivedDataPath.
  # build/bin/ios holds the copied .app, and ios/build holds generated iOS files.

  echo "[clean] Full iOS build cleanup under $ROOT"
  rm_path "$ROOT/build/derived-ios"
  rm_path "$ROOT/build/bin/ios"
  rm_path "$ROOT/ios/build"
  echo "[clean] iOS cleanup done."

fi

