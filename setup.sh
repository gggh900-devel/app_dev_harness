#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OS="$(uname -s)"
ANDROID_HOME_DEFAULT="${HOME}/Android/Sdk"
ANDROID_HOME="${ANDROID_HOME:-$ANDROID_HOME_DEFAULT}"
ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-$ANDROID_HOME}"
SETUP_STAMP_FILE="${ROOT}/.setup.stamp"
ADB_INSTALL_MODE="${ADB_INSTALL_MODE:-zip}"
FORCE_SETUP="${FORCE_SETUP:-0}"
CONFIG_JSON="${ROOT}/config_versions.json"
# Set only by load_config JSON match. Never defaulted to a specific OS.
CONFIG_OS_KEY=""

function log() {
  echo "[setup] $*"
}

function parse_setup_args() {
  local arg
  for arg in "$@"; do
    case "$arg" in
      --zip)
        ADB_INSTALL_MODE="zip"
        ;;
      --rpm)
        ADB_INSTALL_MODE="rpm"
        ;;
      *)
        log "Unknown option: ${arg}"
        exit 1
        ;;
    esac
  done

  case "$ADB_INSTALL_MODE" in
    zip)
      ;;
    rpm)
      if [[ "$OS" != "Linux" ]]; then
        log "--rpm is supported only on Linux."
        exit 1
      fi
      ;;
    *)
      log "Unsupported ADB installation mode: ${ADB_INSTALL_MODE}"
      exit 1
      ;;
  esac
}

# Match host <-> JSON only. Zero package installation.
function load_config() {
  if [[ ! -f "$CONFIG_JSON" ]]; then
    log "Missing ${CONFIG_JSON}"
    exit 1
  fi

  local host_os_name="" host_os_version=""
  case "$OS" in
    Darwin)
      host_os_name="Darwin"
      host_os_version=""
      ;;
    Linux)
      if [[ ! -r /etc/os-release ]]; then
        log "Linux host missing /etc/os-release"
        exit 1
      fi
      # shellcheck disable=SC1091
      source /etc/os-release
      # Connects to JSON: os_name == NAME, os_version == VERSION_ID major
      # e.g. NAME="CentOS Stream" VERSION_ID="10" -> c10s
      host_os_name="${NAME:-}"
      host_os_version="${VERSION_ID%%.*}"
      ;;
    *)
      log "Unsupported uname OS: ${OS}"
      exit 1
      ;;
  esac

  declare -gA CFG_OS_NAME=()
  declare -gA CFG_OS_VERSION=()
  CONFIG_OS_KEY=""

  # shellcheck disable=SC1090
  eval "$(
    CONFIG_JSON="$CONFIG_JSON" \
    HOST_OS_NAME="$host_os_name" \
    HOST_OS_VERSION="$host_os_version" \
    python3 - <<'PY'
import json, os, shlex

cfg = json.load(open(os.environ["CONFIG_JSON"]))
host_name = os.environ["HOST_OS_NAME"]
host_ver = os.environ["HOST_OS_VERSION"]

for key, node in cfg.items():
    print(f"CFG_OS_NAME[{shlex.quote(key)}]={shlex.quote(str(node.get('os_name', '')))}")
    print(f"CFG_OS_VERSION[{shlex.quote(key)}]={shlex.quote(str(node.get('os_version', '')))}")

matched = None
for key, node in cfg.items():
    if str(node.get("os_name", "")) == host_name and str(node.get("os_version", "")) == host_ver:
        matched = key
        break
if matched is None:
    known = ", ".join(
        f"{k}({cfg[k].get('os_name')}/{cfg[k].get('os_version')})" for k in cfg
    )
    raise SystemExit(
        f"No config key matches host os_name={host_name!r} os_version={host_ver!r}. Known: {known}"
    )

c = cfg[matched]
pkgs = c["packages"]

def arr(name, items):
    return f"{name}=(" + " ".join(shlex.quote(str(x)) for x in items) + ")"

print(f"CONFIG_OS_KEY={shlex.quote(matched)}")
print(f"SETUP_VERSION={shlex.quote(str(c['setup_version']))}")
print(f"JDK_VERSION={shlex.quote(str(pkgs['java_major']))}")
print(f"CMDLINE_TOOLS_BUILD={shlex.quote(str(c['cmdline_tools_build']))}")
print(f"AVD_NAME={shlex.quote(c['avd']['name'])}")
print(f"REACT_PROJ_NAME={shlex.quote(c['avd']['name'])}")
print(f"AVD_DEVICE={shlex.quote(c['avd']['device'])}")
print(f"AVD_SYSTEM_IMAGE={shlex.quote(c['avd']['system_image'])}")
print(f"POD_INSTALL={'1' if pkgs.get('pod') else '0'}")
print(arr("DNF_PACKAGES", pkgs.get("dnf", [])))
print(arr("APT_PACKAGES", pkgs.get("apt", [])))
print(arr("PACMAN_PACKAGES", pkgs.get("pacman", [])))
print(arr("RPM_PACKAGES", pkgs.get("rpm", [])))
print(arr("PIP_PACKAGES", pkgs.get("pip", [])))
print(arr("SDK_PACKAGES", pkgs.get("sdk", [])))
print(arr("NPM_ENSURE_PACKAGES", pkgs.get("npm_ensure", [])))
print(arr("BREW_PACKAGES", pkgs.get("brew", [])))
print(arr("GEM_PACKAGES", pkgs.get("gem", [])))
PY
  )"

  AVD_NAME="${AVD_NAME_OVERRIDE:-$AVD_NAME}"
  log "Matched CONFIG_OS_KEY=${CONFIG_OS_KEY} (os_name=${CFG_OS_NAME[$CONFIG_OS_KEY]} os_version=${CFG_OS_VERSION[$CONFIG_OS_KEY]} java_major=${JDK_VERSION})."
}

function compute_setup_key() {
  local lock_hash
  local pkg_hash
  lock_hash="$(cksum "${ROOT}/package-lock.json" | awk '{print $1}')"
  pkg_hash="$(cksum "${ROOT}/package.json" | awk '{print $1}')"
  echo "${SETUP_VERSION}|${CONFIG_OS_KEY}|${lock_hash}|${pkg_hash}"
}

# npm on Unix must install .bin as symlinks. Copied bins break packages whose
# entrypoint does require("./dist/...") (e.g. patch-package postinstall).
function npm_bin_links_healthy() {
  local bin_dir="${ROOT}/node_modules/.bin"
  local f
  local found=0
  [[ -d "${ROOT}/node_modules" ]] || return 1
  [[ -d "$bin_dir" ]] || return 1
  for f in "$bin_dir"/*; do
    [[ -e "$f" || -L "$f" ]] || continue
    found=1
    if [[ ! -L "$f" ]]; then
      return 1
    fi
  done
  [[ "$found" -eq 1 ]]
}

function is_setup_already_done() {
  [[ -f "$SETUP_STAMP_FILE" ]] || return 1
  [[ -d "${ROOT}/node_modules" ]] || return 1
  [[ -f "${ROOT}/.setup.env" ]] || return 1
  npm_bin_links_healthy || return 1
  case "$CONFIG_OS_KEY" in
    c9s|c10s)
      local pkg
      for pkg in ffmpeg-kit-react-native react-native-fs react-native-image-picker; do
        [[ -d "${ROOT}/node_modules/${pkg}" ]] || return 1
      done
      ;;
  esac
  local expected
  expected="$(compute_setup_key)"
  local current
  current="$(<"$SETUP_STAMP_FILE")"
  [[ "$current" == "$expected" ]]
}

function mark_setup_done() {
  compute_setup_key >"$SETUP_STAMP_FILE"
}

# JAVA_HOME resolve only (no package install). Used by write_env_file / skip path.
function ensure_java_home() {
  if [[ -n "${JAVA_HOME:-}" && -x "${JAVA_HOME}/bin/javac" ]]; then
    :
  else
    local javac_path
    javac_path="$(command -v javac || true)"
    if [[ -z "$javac_path" ]]; then
      log "javac not found. Install JDK ${JDK_VERSION} and set JAVA_HOME."
      exit 1
    fi
    JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$javac_path")")")"
    export JAVA_HOME
  fi

  local major
  major="$("$JAVA_HOME/bin/javac" -version 2>&1 | sed -E 's/.* ([0-9]+).*/\1/')"
  if [[ "$major" != "$JDK_VERSION" ]]; then
    local candidate
    for candidate in \
      "/usr/lib/jvm/java-${JDK_VERSION}-openjdk" \
      /usr/lib/jvm/java-"${JDK_VERSION}"-openjdk-* \
      "/usr/lib/jvm/java-${JDK_VERSION}" \
      /usr/lib/jvm/jdk-"${JDK_VERSION}"*
    do
      if [[ -x "${candidate}/bin/javac" ]]; then
        JAVA_HOME="$candidate"
        export JAVA_HOME
        major="$("$JAVA_HOME/bin/javac" -version 2>&1 | sed -E 's/.* ([0-9]+).*/\1/')"
        break
      fi
    done
  fi
  if [[ "$major" != "$JDK_VERSION" ]]; then
    log "JDK ${JDK_VERSION} required; found ${major:-unknown} at JAVA_HOME=${JAVA_HOME}."
    exit 1
  fi
  export PATH="${JAVA_HOME}/bin:${PATH}"
}

# ONLY function that installs packages. Calls no other functions.
# JDK = normal dnf/apt/pacman entry (pinned name in JSON).
# One queue + one loop for every install kind.
function install_linux_packages() {
  echo "[setup] Installing packages for ${CONFIG_OS_KEY} (java_major=${JDK_VERSION})."

  local -a q_kind=()
  local -a q_pkg=()
  local pkg pm="none" i kind
  local pip_bin tmp_zip javac_path major candidate avd_ok

  if command -v dnf >/dev/null 2>&1; then
    pm="dnf"
  elif command -v apt-get >/dev/null 2>&1; then
    pm="apt"
  elif command -v pacman >/dev/null 2>&1; then
    pm="pacman"
  fi

  case "$pm" in
    dnf)
      for pkg in "${DNF_PACKAGES[@]}"; do
        q_kind+=(dnf)
        q_pkg+=("$pkg")
      done
      if [[ "$ADB_INSTALL_MODE" == "rpm" ]]; then
        for pkg in "${RPM_PACKAGES[@]}"; do
          q_kind+=(dnf)
          q_pkg+=("$pkg")
        done
      fi
      ;;
    apt)
      for pkg in "${APT_PACKAGES[@]}"; do
        q_kind+=(apt)
        q_pkg+=("$pkg")
      done
      ;;
    pacman)
      for pkg in "${PACMAN_PACKAGES[@]}"; do
        q_kind+=(pacman)
        q_pkg+=("$pkg")
      done
      ;;
  esac

  for pkg in "${PIP_PACKAGES[@]}"; do
    [[ -n "$pkg" ]] || continue
    q_kind+=(pip)
    q_pkg+=("$pkg")
  done
  for pkg in "${BREW_PACKAGES[@]}"; do
    q_kind+=(brew)
    q_pkg+=("$pkg")
  done

  case "$CONFIG_OS_KEY" in
    c9s|c10s)
      q_kind+=(cmdline)
      q_pkg+=("$CMDLINE_TOOLS_BUILD")
      if [[ "$ADB_INSTALL_MODE" == "zip" ]]; then
        q_kind+=(sdk)
        q_pkg+=("platform-tools")
      fi
      for pkg in "${SDK_PACKAGES[@]}"; do
        q_kind+=(sdk)
        q_pkg+=("$pkg")
      done
      ;;
  esac

  q_kind+=(npm_install)
  q_pkg+=(".")
  for pkg in "${NPM_ENSURE_PACKAGES[@]}"; do
    q_kind+=(npm_ensure)
    q_pkg+=("$pkg")
  done
  for pkg in "${GEM_PACKAGES[@]}"; do
    q_kind+=(gem)
    q_pkg+=("$pkg")
  done
  if [[ "$POD_INSTALL" == "1" ]]; then
    q_kind+=(pod)
    q_pkg+=("ios")
  fi

  if [[ "$pm" == "apt" ]]; then
    if command -v sudo >/dev/null 2>&1; then
      sudo apt-get update -y
    else
      apt-get update -y
    fi
  fi
  if ((${#BREW_PACKAGES[@]} > 0)); then
    if ! command -v brew >/dev/null 2>&1; then
      echo "[setup] Homebrew not found. Install from https://brew.sh"
      exit 1
    fi
    brew update
  fi

  for ((i = 0; i < ${#q_kind[@]}; i++)); do
    kind="${q_kind[i]}"
    pkg="${q_pkg[i]}"
    echo "[setup] install[${kind}]: ${pkg}"
    case "$kind" in
      dnf)
        if command -v sudo >/dev/null 2>&1; then
          sudo dnf install -y --setopt=skip_if_unavailable=True "$pkg"
        else
          dnf install -y --setopt=skip_if_unavailable=True "$pkg"
        fi
        ;;
      apt)
        if command -v sudo >/dev/null 2>&1; then
          sudo apt-get install -y "$pkg"
        else
          apt-get install -y "$pkg"
        fi
        ;;
      pacman)
        if command -v sudo >/dev/null 2>&1; then
          sudo pacman -Sy --noconfirm "$pkg"
        else
          pacman -Sy --noconfirm "$pkg"
        fi
        ;;
      pip)
        pip_bin="$(command -v pip3 || command -v pip || true)"
        if [[ -z "$pip_bin" ]]; then
          echo "[setup] pip/pip3 not found"
          exit 1
        fi
        "$pip_bin" install --user "$pkg"
        ;;
      brew)
        brew install "$pkg"
        ;;
      cmdline)
        mkdir -p "${ANDROID_HOME}/cmdline-tools"
        if [[ ! -x "${ANDROID_HOME}/cmdline-tools/latest/bin/sdkmanager" ]]; then
          tmp_zip="${ROOT}/.android-cmdline-tools.zip"
          curl -L -o "$tmp_zip" \
            "https://dl.google.com/android/repository/commandlinetools-linux-${pkg}_latest.zip"
          unzip -o "$tmp_zip" -d "${ANDROID_HOME}/cmdline-tools"
          rm -f "$tmp_zip"
          if [[ -d "${ANDROID_HOME}/cmdline-tools/cmdline-tools" ]]; then
            rm -rf "${ANDROID_HOME}/cmdline-tools/latest"
            mv "${ANDROID_HOME}/cmdline-tools/cmdline-tools" \
              "${ANDROID_HOME}/cmdline-tools/latest"
          fi
        fi
        export ANDROID_HOME ANDROID_SDK_ROOT
        export PATH="${ANDROID_HOME}/cmdline-tools/latest/bin:${ANDROID_HOME}/emulator:${PATH}"
        yes | sdkmanager --licenses >/dev/null || true
        ;;
      sdk)
        # sdkmanager uses CR progress frames; collapse to LF and drop bar spam.
        sdkmanager "$pkg" 2>&1 | tr '\r' '\n' | awk '/^\[.*%[ ]/ { next } NF { print }'
        ;;
      npm_install)
        rm -rf "${ROOT}/node_modules/.bin"
        if [[ -d "${ROOT}/node_modules" ]] && ! npm_bin_links_healthy; then
          log "Broken node_modules/.bin detected (non-symlink bins); removing so npm can recreate links."
          rm -rf "${ROOT}/node_modules/.bin"
        fi
        (
          cd "$ROOT"
          npm install
        )
        if ! npm_bin_links_healthy; then
          log "npm install left broken .bin links; wiping node_modules and retrying."
          rm -rf "${ROOT}/node_modules"
          (
            cd "$ROOT"
            npm install
          )
        fi
        if ! npm_bin_links_healthy; then
          log "Failed to create symlink-based node_modules/.bin (required for patch-package)."
          exit 1
        fi
        ;;
      npm_ensure)
        if [[ ! -d "${ROOT}/node_modules/${pkg}" ]]; then
          (
            cd "$ROOT"
            npm install "$pkg"
          )
        fi
        ;;
      gem)
        gem install "$pkg" --user-install || true
        ;;
      pod)
        (
          cd "${ROOT}/ios"
          bundle install
          bundle exec pod install
        )
        ;;
      *)
        echo "[setup] Unknown install kind: ${kind}"
        exit 1
        ;;
    esac
  done

  if [[ "$ADB_INSTALL_MODE" == "rpm" ]] && ! command -v adb >/dev/null 2>&1; then
    echo "[setup] RPM mode: adb not on PATH after install."
    exit 1
  fi

  case "$CONFIG_OS_KEY" in
    darwin)
      if ! command -v python >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1; then
        mkdir -p "${HOME}/.local/bin"
        ln -sfn "$(command -v python3)" "${HOME}/.local/bin/python"
        export PATH="${HOME}/.local/bin:${PATH}"
      fi
      if ! command -v xcodebuild >/dev/null 2>&1; then
        echo "[setup] Xcode is required for iOS. Install Xcode from App Store, open once, then re-run setup.sh."
        exit 1
      fi
      if ! xcodebuild -version >/dev/null 2>&1; then
        local xcode_dev="/Applications/Xcode.app/Contents/Developer"
        if [[ -d "$xcode_dev" ]]; then
          echo "[setup] Switching xcode-select to ${xcode_dev}."
          if command -v sudo >/dev/null 2>&1; then
            sudo xcode-select -s "$xcode_dev"
          else
            xcode-select -s "$xcode_dev"
          fi
        else
          echo "[setup] Xcode.app not found at /Applications/Xcode.app."
          exit 1
        fi
      fi
      if ! xcodebuild -version >/dev/null 2>&1; then
        echo "[setup] xcodebuild still cannot report a version."
        exit 1
      fi
      ;;
    c9s|c10s)
      if [[ -z "${JAVA_HOME:-}" || ! -x "${JAVA_HOME}/bin/javac" ]]; then
        javac_path="$(command -v javac || true)"
        if [[ -z "$javac_path" ]]; then
          echo "[setup] javac not found"
          exit 1
        fi
        JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$javac_path")")")"
        export JAVA_HOME
      fi
      major="$("$JAVA_HOME/bin/javac" -version 2>&1 | sed -E 's/.* ([0-9]+).*/\1/')"
      if [[ "$major" != "$JDK_VERSION" ]]; then
        for candidate in \
          "/usr/lib/jvm/java-${JDK_VERSION}-openjdk" \
          /usr/lib/jvm/java-"${JDK_VERSION}"-openjdk-* \
          "/usr/lib/jvm/java-${JDK_VERSION}" \
          /usr/lib/jvm/jdk-"${JDK_VERSION}"*
        do
          if [[ -x "${candidate}/bin/javac" ]]; then
            JAVA_HOME="$candidate"
            export JAVA_HOME
            major="$("$JAVA_HOME/bin/javac" -version 2>&1 | sed -E 's/.* ([0-9]+).*/\1/')"
            break
          fi
        done
      fi
      if [[ "$major" != "$JDK_VERSION" ]]; then
        echo "[setup] java_major ${JDK_VERSION} required; found ${major:-unknown}"
        exit 1
      fi
      export PATH="${JAVA_HOME}/bin:${PATH}"

      avd_ok=0
      if [[ -f "${HOME}/.android/avd/${AVD_NAME}.ini" ]]; then
        avd_ok=1
      elif [[ -x "${ANDROID_HOME}/emulator/emulator" ]] \
        && "${ANDROID_HOME}/emulator/emulator" -list-avds 2>/dev/null | grep -qx "${AVD_NAME}"; then
        avd_ok=1
      elif command -v emulator >/dev/null 2>&1 \
        && emulator -list-avds 2>/dev/null | grep -qx "${AVD_NAME}"; then
        avd_ok=1
      fi
      if [[ "$avd_ok" -eq 0 ]]; then
        echo "[setup] Creating AVD ${AVD_NAME}"
        if ! echo no | avdmanager create avd \
          -n "${AVD_NAME}" -k "${AVD_SYSTEM_IMAGE}" -d "${AVD_DEVICE}" >/dev/null 2>&1; then
          if [[ ! -f "${HOME}/.android/avd/${AVD_NAME}.ini" ]]; then
            echo "[setup] Failed to create AVD ${AVD_NAME}"
            exit 1
          fi
        fi
      else
        echo "[setup] AVD ${AVD_NAME} already present."
      fi
      sed -i 's/^hw\.gpu\.enabled = .*/hw.gpu.enabled = yes/' \
        "${HOME}/.android/avd/${AVD_NAME}.avd/config.ini"
      sed -i 's/^hw\.gpu\.mode = .*/hw.gpu.mode = swiftshader/' \
        "${HOME}/.android/avd/${AVD_NAME}.avd/config.ini"

      if [[ -x "${ANDROID_HOME}/platform-tools/adb" ]]; then
        if command -v sudo >/dev/null 2>&1; then
          sudo ln -sfn "${ANDROID_HOME}/platform-tools/adb" /usr/bin/adb
        else
          ln -sfn "${ANDROID_HOME}/platform-tools/adb" /usr/bin/adb
        fi
      fi
      if [[ -x "${ANDROID_HOME}/emulator/emulator" ]]; then
        if command -v sudo >/dev/null 2>&1; then
          sudo ln -sfn "${ANDROID_HOME}/emulator/emulator" /usr/bin/emulator
        else
          ln -sfn "${ANDROID_HOME}/emulator/emulator" /usr/bin/emulator
        fi
      fi
      ;;
  esac
}

function write_env_file() {
  case "$CONFIG_OS_KEY" in
    darwin)
      cat > "${ROOT}/.setup.env" <<EOF
# Apple host (Darwin): Android SDK setup skipped.
# ~/.local/bin: python shim for build.sh job_ios
export PATH="\${HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:\$PATH"
export REACT_PROJ_NAME="${REACT_PROJ_NAME}"
EOF
      log "Wrote Apple/iOS environment exports to ${ROOT}/.setup.env (Android skipped)."
      return 0
      ;;
  esac

  ensure_java_home
  cat > "${ROOT}/.setup.env" <<EOF
export ANDROID_HOME="${ANDROID_HOME}"
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT}"
export JAVA_HOME="${JAVA_HOME}"
export REACT_PROJ_NAME="${REACT_PROJ_NAME}"
EOF
  if [[ "$ADB_INSTALL_MODE" == "zip" ]]; then
    cat >> "${ROOT}/.setup.env" <<EOF
export PATH="\$JAVA_HOME/bin:\$ANDROID_HOME/platform-tools:\$ANDROID_HOME/emulator:\$ANDROID_HOME/cmdline-tools/latest/bin:\$PATH"
EOF
  else
    cat >> "${ROOT}/.setup.env" <<EOF
export PATH="\$JAVA_HOME/bin:\$ANDROID_HOME/emulator:\$ANDROID_HOME/cmdline-tools/latest/bin:\$PATH"
EOF
  fi
  log "Wrote environment exports to ${ROOT}/.setup.env"
}

function resolve_latest_foojay_version() {
  local metadata
  local metadata_url
  local version
  metadata_url="https://plugins.gradle.org/m2/org/gradle/toolchains/foojay-resolver-convention/org.gradle.toolchains.foojay-resolver-convention.gradle.plugin/maven-metadata.xml"

  metadata=$(curl -fsSL "$metadata_url") || {
    log "Unable to query Foojay resolver metadata."
    return 1
  }
  version=$(
    printf '%s\n' "$metadata" \
      | perl -ne 'print "$1\n" if m{<release>([^<]+)</release>}'
  )
  if [[ -z "$version" ]]; then
    log "Foojay resolver metadata contains no release version."
    return 1
  fi
  printf '%s\n' "$version"
}

function patch_react_native_foojay_resolver() {
  local settings_file
  local version
  settings_file="${ROOT}/node_modules/@react-native/gradle-plugin/settings.gradle.kts"

  [[ -f "$settings_file" ]] || return 0
  grep -Eq 'org\.gradle\.toolchains\.foojay-resolver-convention' \
    "$settings_file" || return 0

  version=$(resolve_latest_foojay_version) || exit 1
  log "Using Foojay resolver release ${version}."

  FOOJAY_VERSION="$version" perl -0pi -e '
    s{
      (id\("org\.gradle\.toolchains\.foojay-resolver-convention"\)\.version\(")
      [^"]+
      ("\))
    }{$1$ENV{FOOJAY_VERSION}$2}gx
  ' "$settings_file"
}

function patch_sqlite_gradle_jcenter() {
  local f
  for f in \
    "${ROOT}/node_modules/react-native-sqlite-storage/platforms/android/build.gradle" \
    "${ROOT}/node_modules/react-native-sqlite-storage/platforms/android-native/build.gradle"
  do
    [[ -f "$f" ]] || continue
    if grep -Eq 'jcenter\(\)' "$f"; then
      log "Patching ${f#"${ROOT}/"} jcenter() -> mavenCentral()."
      perl -0pi -e 's/jcenter\(\)/mavenCentral()/g' "$f"
    fi
  done
}

function patch_sqlite_rn_config() {
  local cfg="${ROOT}/node_modules/react-native-sqlite-storage/react-native.config.js"
  [[ -f "$cfg" ]] || return 0
  if grep -Eq "project: '\\./platforms/ios/SQLite\\.xcodeproj'" "$cfg"; then
    log "Patching react-native-sqlite-storage react-native.config.js ios.project -> ios: {}."
    perl -0pi -e "s/ios:\s*\{\s*project:\s*'\\.\\/platforms\\/ios\\/SQLite\\.xcodeproj'\s*\}/ios: {}/s" "$cfg"
  fi
}

function patch_ffmpeg_kit_android_gradle() {
  local f="${ROOT}/node_modules/ffmpeg-kit-react-native/android/build.gradle"
  [[ -f "$f" ]] || return 0

  if ! grep -Eq 'flatDir[[:space:]]*\{[^}]*app/libs' "$f"; then
    log "Patching ffmpeg-kit-react-native android/build.gradle flatDir -> app/libs."
    perl -0pi -e 's/repositories \{\n  mavenCentral\(\)\n  google\(\)/repositories {\n  flatDir {\n    dirs "\${rootProject.projectDir}\/app\/libs"\n  }\n  mavenCentral()\n  google()/s' "$f"
  fi

  if grep -Eq "com\.arthenica:ffmpeg-kit-" "$f"; then
    log "Patching ffmpeg-kit-react-native android/build.gradle to local full-gpl aar."
    perl -0pi -e "s/implementation 'com\\.arthenica:ffmpeg-kit-' \\+ safePackageName\\(safeExtGet\\('ffmpegKitPackage', 'https'\\)\\) \\+ ':' \\+ safePackageVersion\\(safeExtGet\\('ffmpegKitPackage', 'https'\\)\\)/implementation(name: 'ffmpeg-kit-full-gpl', ext: 'aar')/g" "$f"
  fi
}

function main() {
  parse_setup_args "$@"
  load_config
  log "Starting setup for ${CONFIG_OS_KEY} with adb mode: ${ADB_INSTALL_MODE}."

  if [[ "$FORCE_SETUP" != "1" ]] && is_setup_already_done; then
    log "Setup already completed for current lockfile/OS. Skipping installs."
    case "$CONFIG_OS_KEY" in
      c9s|c10s)
        ensure_java_home
        ;;
      darwin)
        ;;
      *)
        log "Unhandled CONFIG_OS_KEY=${CONFIG_OS_KEY}"
        exit 1
        ;;
    esac
    write_env_file
    patch_react_native_foojay_resolver
    patch_sqlite_gradle_jcenter
    patch_sqlite_rn_config
    patch_ffmpeg_kit_android_gradle
    log "Setup skip complete."
    return 0
  fi

  case "$CONFIG_OS_KEY" in
    c9s|c10s|darwin)
      install_linux_packages
      ;;
    *)
      log "Unhandled CONFIG_OS_KEY=${CONFIG_OS_KEY}"
      exit 1
      ;;
  esac

  patch_react_native_foojay_resolver
  patch_sqlite_gradle_jcenter
  patch_sqlite_rn_config
  patch_ffmpeg_kit_android_gradle
  write_env_file
  mark_setup_done

  log "Setup complete."
  log "Next step: source ${ROOT}/.setup.env"
  log "Then run: ./buildwrapper.sh"
}

main "$@"
