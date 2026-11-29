#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Source .setup.env so REACT_PROJ_NAME is set.
# Same early source build.sh uses before project paths.
# set -u then expands that name in later commands.

if [[ -f "$ROOT/.setup.env" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.setup.env"
fi

PLATFORM="auto"
EMU_REQUESTED=0
EMU_GPU=""
MOUNT_HOST_PATH=""
MOUNT_SIZE=""
MOUNT_SIZE_NORM=""
MOUNT_SDCARD_IMG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    auto|android|ios)
      PLATFORM="$1"
      shift
      ;;
    --emu)
      EMU_REQUESTED=1
      EMU_GPU="swiftshader_indirect"
      shift
      ;;
    --emu=*)
      EMU_REQUESTED=1
      case "${1#--emu=}" in
        auto)
          EMU_GPU="auto"
          ;;
        host)
          EMU_GPU="host"
          ;;
        software)
          EMU_GPU="software"
          ;;
        lavapipe)
          EMU_GPU="lavapipe"
          ;;
        swiftshader)
          EMU_GPU="swiftshader_indirect"
          ;;
        swangle)
          EMU_GPU="swangle"
          ;;
        *)
          echo "Unsupported --emu value: ${1#--emu=} (supported: auto|host|software|lavapipe|swiftshader|swangle)"
          exit 1
          ;;
      esac
      shift
      ;;
    --mount=*)
      MOUNT_HOST_PATH="${1#--mount=}"
      shift
      ;;
    --mount_size=*)
      MOUNT_SIZE="${1#--mount_size=}"
      shift
      ;;
    --help|-h)
      cat <<'EOF'
Usage: ./run.sh [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]

  auto|android|ios   Platform (default: auto)
  --emu              Force Android emulator with SwiftShader GPU
  --emu=<gpu>        Force emulator; <gpu>: auto|host|software|lavapipe|swiftshader|swangle
  --mount=<host_path>
                     adb push host dir into emulator at /mnt/host (requires --emu)
  --mount_size=<size>
                     Dedicated SD-card size for /mnt/host (e.g. 64G, 512M, 64GB); requires --mount
  --help, -h         Show this help

Without --emu, Android prefers a USB device, then falls back to the emulator.
EOF
      exit 0
      ;;
    *)
      echo "Usage: $0 [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]"
      exit 1
      ;;
  esac
done

if [[ -n "$MOUNT_HOST_PATH" ]]; then
  # Bash does not expand ~ in --mount=~/... or --mount="~/..."
  MOUNT_HOST_PATH="${MOUNT_HOST_PATH/#\~/$HOME}"
fi
if [[ -n "$MOUNT_HOST_PATH" && "$EMU_REQUESTED" -ne 1 ]]; then
  echo "--mount requires --emu"
  exit 1
fi
if [[ -n "$MOUNT_HOST_PATH" && ! -d "$MOUNT_HOST_PATH" ]]; then
  echo "--mount path is not a directory: $MOUNT_HOST_PATH"
  exit 1
fi
if [[ -n "$MOUNT_SIZE" && -z "$MOUNT_HOST_PATH" ]]; then
  echo "--mount_size requires --mount"
  exit 1
fi
if [[ -n "$MOUNT_SIZE" && "$EMU_REQUESTED" -ne 1 ]]; then
  echo "--mount_size requires --emu"
  exit 1
fi
if [[ -n "$MOUNT_SIZE" ]]; then
  case "$MOUNT_SIZE" in
    *GB) MOUNT_SIZE_NORM="${MOUNT_SIZE%GB}G" ;;
    *MB) MOUNT_SIZE_NORM="${MOUNT_SIZE%MB}M" ;;
    *G|*M) MOUNT_SIZE_NORM="$MOUNT_SIZE" ;;
    *)
      echo "Unsupported --mount_size: $MOUNT_SIZE (use e.g. 64G, 512M, 64GB, 512MB)"
      exit 1
      ;;
  esac
  if [[ ! "$MOUNT_SIZE_NORM" =~ ^[0-9]+[MG]$ ]]; then
    echo "Unsupported --mount_size: $MOUNT_SIZE (use e.g. 64G, 512M, 64GB, 512MB)"
    exit 1
  fi
  MOUNT_SDCARD_IMG="/tmp/${REACT_PROJ_NAME}_mount_${MOUNT_SIZE_NORM}.img"
fi

AVD_NAME="${AVD_NAME:-$REACT_PROJ_NAME}"
ANDROID_PKG="${ANDROID_PKG:-com.${REACT_PROJ_NAME}}"
ANDROID_ACTIVITY="${ANDROID_ACTIVITY:-.MainActivity}"

function is_apple_host() {
  [[ "$(uname -s)" == "Darwin" ]]
}

function ensure_android_env() {
  if [[ -f "$ROOT/.setup.env" ]]; then
    # shellcheck disable=SC1091
    source "$ROOT/.setup.env"
  fi
  export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
  export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
  export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
}

function start_android_emulator_if_needed() {
  if adb devices | awk 'NR>1 && $2=="device"{found=1} END{exit(found?0:1)}'; then
    if [[ -n "$MOUNT_SIZE" ]]; then
      echo "--mount_size needs a fresh emulator start (quit emu and re-run)."
      exit 1
    fi
    echo "Android device/emulator already available."
  else
    echo "Starting emulator: $AVD_NAME"
    local emu_extra=()
    if [[ -n "$MOUNT_SIZE" ]]; then
      local mksdcard_bin="${ANDROID_HOME}/emulator/mksdcard"
      if [[ ! -x "$mksdcard_bin" ]]; then
        mksdcard_bin="$(command -v mksdcard 2>/dev/null || true)"
      fi
      if [[ -z "$mksdcard_bin" || ! -x "$mksdcard_bin" ]]; then
        echo "mksdcard not found (expected under ANDROID_HOME/emulator)."
        exit 1
      fi
      if [[ ! -f "$MOUNT_SDCARD_IMG" ]]; then
        echo "Creating mount SD image: $MOUNT_SDCARD_IMG ($MOUNT_SIZE_NORM)"
        "$mksdcard_bin" "$MOUNT_SIZE_NORM" "$MOUNT_SDCARD_IMG"
      fi
      emu_extra=( -sdcard "$MOUNT_SDCARD_IMG" )
    fi
    nohup emulator -avd "$AVD_NAME" -no-snapshot -gpu "${EMU_GPU:-swiftshader_indirect}" -no-boot-anim \
      "${emu_extra[@]}" >/tmp/${REACT_PROJ_NAME}_emulator.log 2>&1 &

    echo "Waiting for emulator to appear in adb..."
    timeout 240 bash -c 'until adb devices | awk "NR>1 && \$2==\"device\"{ok=1} END{exit(ok?0:1)}"; do sleep 3; done'
    echo "Waiting for emulator boot completed..."
    timeout 300 bash -c \
      'until [[ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d "\r")" == "1" ]]; do sleep 3; done'
  fi

  if [[ -n "$MOUNT_HOST_PATH" ]]; then
    echo "Pushing host path into emulator: $MOUNT_HOST_PATH -> /mnt/host"
    adb wait-for-device
    adb root >/dev/null
    adb wait-for-device
    adb shell mkdir -p /mnt/host
    if [[ -n "$MOUNT_SIZE" ]]; then
      adb shell mount -o bind /sdcard /mnt/host
    fi
    adb push "${MOUNT_HOST_PATH}/." /mnt/host/
  fi
}

function get_usb_device_id() {
  adb devices | awk 'NR>1 && $2=="device" && $1 !~ /^emulator-/{print $1; exit}'
}

function ensure_metro() {
  if curl -sf http://127.0.0.1:8081/status 2>/dev/null | grep -q 'packager-status:running'; then
    echo "Metro already running on 8081."
    return 0
  fi
  echo "Starting Metro in background..."
  nohup npm start -- --port 8081 >/tmp/${REACT_PROJ_NAME}_metro.log 2>&1 &
  timeout 90 bash -c \
    'until curl -sf http://127.0.0.1:8081/status 2>/dev/null | grep -q "packager-status:running"; do sleep 1; done'
}

function run_android() {
  if is_apple_host; then
    echo "Apple/macOS detected: Android launch skipped (use Linux/Android host, or pass ios)."
    return 0
  fi

  ensure_android_env

  "$ROOT/build.sh"

  echo "Build succeeded. Launching app with npm..."
  (
    cd "$ROOT"
    local usb_device_id
    local launch_target
    case "$EMU_REQUESTED" in
      1) launch_target="emu" ;;
      *)
        usb_device_id="$(get_usb_device_id || true)"
        case "${usb_device_id:-}" in
          "") launch_target="emu_fallback" ;;
          *)  launch_target="usb" ;;
        esac
        ;;
    esac
    case "$launch_target" in
      emu)
        echo "Explicit --emu: launching emulator (-gpu ${EMU_GPU:-swiftshader_indirect})."
        start_android_emulator_if_needed
        ensure_metro
        npm run android -- --no-packager
        ;;
      usb)
        echo "USB Android device detected: $usb_device_id (launch target: physical device)"
        ensure_metro
        npm run android -- --no-packager --deviceId "$usb_device_id"
        ;;
      emu_fallback)
        echo "No USB Android device detected. Using emulator."
        start_android_emulator_if_needed
        ensure_metro
        npm run android -- --no-packager
        ;;
    esac
  )
}

function has_macos_ios_tooling() {
  [[ "$(uname -s)" == "Darwin" ]] && command -v xcodebuild >/dev/null 2>&1
}

function get_ios_usb_device_udid() {
  xcrun xctrace list devices 2>/dev/null \
    | rg -v "Simulator|unavailable|MacBook|Mac mini|Mac Pro|Mac Studio|iMac|Apple Watch|Apple TV" \
    | rg -i "iPhone|iPad" \
    | rg -o "[0-9A-F-]{36}" \
    | head -n 1
}

function start_ios_simulator_if_needed() {
  local booted_udid
  booted_udid="$(xcrun simctl list devices | rg "Booted" | rg -o "[0-9A-F-]{36}" | head -n 1 || true)"
  if [[ -n "$booted_udid" ]]; then
    echo "iOS simulator already booted: $booted_udid"
    return 0
  fi

  local sim_udid
  sim_udid="$(xcrun simctl list devices available | rg "iPhone" | rg -o "[0-9A-F-]{36}" | head -n 1 || true)"
  if [[ -z "$sim_udid" ]]; then
    echo "No available iOS simulator device found."
    return 1
  fi

  echo "Booting iOS simulator: $sim_udid"
  xcrun simctl boot "$sim_udid" >/dev/null 2>&1 || true
  open -a Simulator >/dev/null 2>&1 || true
}

function run_ios() {
  if ! has_macos_ios_tooling; then
    echo "iOS simulator/device launch requires macOS + Xcode. Skipping iOS."
    return 0
  fi

  if ! command -v xcodebuild >/dev/null 2>&1; then
    echo "xcodebuild not found. iOS launch requires macOS + Xcode."
    exit 1
  fi

  "$ROOT/build.sh" ios

  local ios_udid
  ios_udid="$(get_ios_usb_device_udid || true)"

  (
    cd "$ROOT"
    if [[ -n "$ios_udid" ]]; then
      echo "USB iOS device detected: $ios_udid (launch target: physical device)"
      npm run ios -- --udid "$ios_udid"
    else
      echo "No USB iOS device detected. Using iOS simulator."
      start_ios_simulator_if_needed
      npm run ios
    fi
  )
}

function run_auto() {
  if is_apple_host; then
    echo "Auto mode (Apple/macOS): iOS only; Android skipped."
    run_ios
    return 0
  fi
  echo "Auto mode: prefer physical USB devices; fallback to simulators."
  run_android
  run_ios
}

case "$PLATFORM" in
  android)
    run_android
    ;;
  ios)
    case "$EMU_REQUESTED" in
      1) echo "--emu is Android-only."; exit 1 ;;
    esac
    run_ios
    ;;
  auto)
    run_auto
    ;;
  *)
    echo "Usage: $0 [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]"
    exit 1
    ;;
esac
