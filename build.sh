#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_ANDROID="$ROOT/build/bin/android"
OUT_IOS="$ROOT/build/bin/ios"

function is_apple_host() {
  [[ "$(uname -s)" == "Darwin" ]]
}

mkdir -p "$OUT_ANDROID" "$OUT_IOS"

if [[ -f "$ROOT/.setup.env" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.setup.env"
fi

function patch_sqlite_gradle_jcenter() {
  local f
  for f in \
    "${ROOT}/node_modules/react-native-sqlite-storage/platforms/android/build.gradle" \
    "${ROOT}/node_modules/react-native-sqlite-storage/platforms/android-native/build.gradle"
  do
    [[ -f "$f" ]] || continue
    if grep -Eq 'jcenter\(\)' "$f"; then
      echo "[build] Patching $(basename "$(dirname "$f")")/build.gradle jcenter() -> mavenCentral()."
      perl -0pi -e 's/jcenter\(\)/mavenCentral()/g' "$f"
    fi
  done
}

function patch_sqlite_rn_config() {
  local cfg="${ROOT}/node_modules/react-native-sqlite-storage/react-native.config.js"
  [[ -f "$cfg" ]] || return 0
  if grep -Eq "project: '\\./platforms/ios/SQLite\\.xcodeproj'" "$cfg"; then
    echo "[build] Patching react-native-sqlite-storage react-native.config.js ios.project -> ios: {}."
    perl -0pi -e "s/ios:\s*\{\s*project:\s*'\\.\\/platforms\\/ios\\/SQLite\\.xcodeproj'\s*\}/ios: {}/s" "$cfg"
  fi
}

patch_sqlite_gradle_jcenter
patch_sqlite_rn_config

function job_lint() {
  npm run lint
}

function job_typecheck() {
  npx tsc --noEmit
}

function job_test() {
  npm test -- --ci
}

function job_android() {
  if is_apple_host; then
    echo "Apple/macOS detected: Android build skipped."
    return 0
  fi

  export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
  export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
  if [[ ! -d "$ANDROID_HOME" ]]; then
    echo "[build] ANDROID_HOME missing: $ANDROID_HOME"
    exit 1
  fi
  printf 'sdk.dir=%s\n' "$ANDROID_HOME" >"$ROOT/android/local.properties"
  if [[ -n "${JAVA_HOME:-}" ]]; then
    export PATH="$JAVA_HOME/bin:$PATH"
  fi
  export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"

  (
    cd "$ROOT/android"
    ./gradlew clean assembleDebug assembleRelease
  )

  cp -f "$ROOT/android/app/build/outputs/apk/debug/app-debug.apk" "$OUT_ANDROID/" || true
  cp -f "$ROOT/android/app/build/outputs/apk/release/app-release.apk" "$OUT_ANDROID/" || true
  cp -f "$ROOT/android/app/build/outputs/bundle/release/"*.aab "$OUT_ANDROID/" || true
}

function job_ios() {
  if ! command -v xcodebuild >/dev/null 2>&1; then
    echo "xcodebuild not found (iOS build requires macOS + Xcode). Skipping iOS build."
    return 0
  fi

  (
    cd "$ROOT/ios"
    bundle install
    bundle exec pod install
  )

  xcodebuild \
    -workspace "$ROOT/ios/${REACT_PROJ_NAME}.xcworkspace" \
    -scheme "${REACT_PROJ_NAME}" \
    -configuration Release \
    -sdk iphonesimulator \
    -derivedDataPath "$ROOT/build/derived-ios" \
    build

  APP_PATH="$(python - <<'PY'
import os
root = os.path.abspath("build/derived-ios")
found = ""
for base, dirs, files in os.walk(root):
    for d in dirs:
        if d.endswith(".app"):
            found = os.path.join(base, d)
            break
    if found:
        break
print(found)
PY
)"

  if [[ -n "$APP_PATH" && -d "$APP_PATH" ]]; then
    cp -R "$APP_PATH" "$OUT_IOS/"
  fi
}

case "${1:-all}" in
  lint)
    job_lint
    ;;
  typecheck)
    job_typecheck
    ;;
  test)
    job_test
    ;;
  android)
    job_android
    ;;
  ios)
    job_ios
    ;;
  all)
    job_lint
    job_typecheck
    job_test
    job_android
    job_ios
    ;;
  *)
    echo "Usage: $0 [all|lint|typecheck|test|android|ios]"
    exit 1
    ;;
esac

echo "Done. Artifacts staged in:"
echo "  $OUT_ANDROID"
echo "  $OUT_IOS"
