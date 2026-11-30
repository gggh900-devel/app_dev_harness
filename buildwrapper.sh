#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_SCRIPT="$SCRIPT_DIR/build.sh"
SETUP_SCRIPT="$SCRIPT_DIR/setup.sh"
LOG_DIR="$PWD/log"
FILENAME="$(basename "$BUILD_SCRIPT")"

if [[ ! -x "$BUILD_SCRIPT" ]]; then
  echo "Build script not found or not executable: $BUILD_SCRIPT"
  exit 1
fi

if [[ ! -x "$SETUP_SCRIPT" ]]; then
  echo "Setup script not found or not executable: $SETUP_SCRIPT"
  exit 1
fi

mkdir -p "$LOG_DIR"

index=0
while [[ -e "$LOG_DIR/$FILENAME-$index.log" ]]; do
  index=$((index + 1))
done

LOG_FILE="$LOG_DIR/$FILENAME-$index.log"
echo "Writing build log to: $LOG_FILE"

#
# /tmp/sudo_pw.aes is reused when it already exists.
# --sudo=<pw> is encrypted to that file only when it is missing.
# sudo -S -v reads the decrypted password so later sudo does not prompt.
#

args=()
for a in "$@"; do [[ $a == --sudo=* ]] && SUDO_PW="${a#--sudo=}" || args+=("$a"); done
set -- "${args[@]}"
[[ -f /tmp/sudo_pw.aes ]] || printf '%s' "$SUDO_PW" | openssl enc -aes-256-cbc -pbkdf2 -pass pass: -out /tmp/sudo_pw.aes
sudo -S -p '' -v < <(openssl enc -d -aes-256-cbc -pbkdf2 -pass pass: -in /tmp/sudo_pw.aes; echo)

(
  cd "$SCRIPT_DIR"
  echo "=== Running setup.sh ==="
  "$SETUP_SCRIPT"
  if [[ -f "$SCRIPT_DIR/.setup.env" ]]; then
    # shellcheck disable=SC1091
    source "$SCRIPT_DIR/.setup.env"
  fi
  echo "=== Running build.sh ==="
  "$BUILD_SCRIPT" "$@"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    echo "=== build.sh succeeded; launching iOS app (Apple host; Android skipped) ==="
    npm run ios
  else
    echo "=== build.sh succeeded; launching Android app ==="
    npm run android
  fi
) >"$LOG_FILE" 2>&1
