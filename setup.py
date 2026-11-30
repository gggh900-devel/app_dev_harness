#!/usr/bin/env python
import glob
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OS = os.uname().sysname
ANDROID_HOME_DEFAULT = os.path.join(os.environ["HOME"], "Android", "Sdk")
ANDROID_HOME = os.environ["ANDROID_HOME"] if "ANDROID_HOME" in os.environ else ANDROID_HOME_DEFAULT
ANDROID_SDK_ROOT = os.environ["ANDROID_SDK_ROOT"] if "ANDROID_SDK_ROOT" in os.environ else ANDROID_HOME
SETUP_STAMP_FILE = os.path.join(ROOT, ".setup.stamp")
ADB_INSTALL_MODE = os.environ["ADB_INSTALL_MODE"] if "ADB_INSTALL_MODE" in os.environ else "zip"
FORCE_SETUP = os.environ["FORCE_SETUP"] if "FORCE_SETUP" in os.environ else "0"
CONFIG_JSON = os.path.join(ROOT, "config_versions.json")
# Set only by load_config JSON match. Never defaulted to a specific OS.
CONFIG_OS_KEY = ""


#
# input:
#   args - message parts printed after [setup]
# output:
#   None - nothing returned to the caller
#
def log(*args):
    print("[setup] " + " ".join(str(a) for a in args))


#
# input:
#   args - CLI options such as --zip or --rpm
# output:
#   None - sets ADB_INSTALL_MODE or exits
#
def parse_setup_args(*args):
    global ADB_INSTALL_MODE

    for arg in args:

        #
        # Map each CLI flag to ADB_INSTALL_MODE.
        # Reject any unknown option immediately.
        # Keep zip/rpm as the only accepted modes.
        #

        if arg == "--zip":
            ADB_INSTALL_MODE = "zip"
        elif arg == "--rpm":
            ADB_INSTALL_MODE = "rpm"
        else:
            log("Unknown option: " + arg)
            sys.exit(1)

    #
    # Validate ADB_INSTALL_MODE after parsing.
    # rpm is Linux-only; anything else is fatal.
    # zip needs no extra host checks here.
    #

    if ADB_INSTALL_MODE == "zip":
        pass
    elif ADB_INSTALL_MODE == "rpm":
        if OS != "Linux":
            log("--rpm is supported only on Linux.")
            sys.exit(1)
    else:
        log("Unsupported ADB installation mode: " + ADB_INSTALL_MODE)
        sys.exit(1)


#
# input:
#   OS - mandatory OS scope key such as c9s, c10s, or darwin
#   ver_snapshot - optional snapshot key under ver_snapshot; empty skips it
# output:
#   db - JSON object for the selected OS or ver_snapshot scope
#
def read_json_build_conf(OS, ver_snapshot=""):
    if not os.path.isfile(CONFIG_JSON):
        log("Missing " + CONFIG_JSON)
        sys.exit(1)

    #
    # Read config_versions.json and select under top-level OS.
    # Non-empty ver_snapshot returns that snapshot node.
    # Empty ver_snapshot returns the whole OS node.
    #

    with open(CONFIG_JSON, "r") as f:
        root = json.load(f)
    db = root["OS"][OS]
    if ver_snapshot != "":
        db = db["ver_snapshot"][ver_snapshot]
    return db


# Match host <-> JSON only. Zero package installation.
#
# input:
#   None - no parameters
# output:
#   None - sets config globals or exits
#
def load_config():
    global CONFIG_OS_KEY
    global CFG_OS_NAME
    global CFG_OS_VERSION
    global SETUP_VERSION
    global JDK_VERSION
    global CMDLINE_TOOLS_BUILD
    global AVD_NAME
    global REACT_PROJ_NAME
    global AVD_DEVICE
    global AVD_SYSTEM_IMAGE
    global POD_INSTALL
    global DNF_PACKAGES
    global APT_PACKAGES
    global PACMAN_PACKAGES
    global RPM_PACKAGES
    global PIP_PACKAGES
    global SDK_PACKAGES
    global NPM_ENSURE_PACKAGES
    global BREW_PACKAGES
    global GEM_PACKAGES
    global NPM_VERSIONS
    global FOOJAY_VERSION
    global PLATFORM_TOOLS

    if not os.path.isfile(CONFIG_JSON):
        log("Missing " + CONFIG_JSON)
        sys.exit(1)

    host_os_name = ""
    host_os_version = ""

    #
    # Derive host_os_name / host_os_version from uname.
    # Darwin has empty version; Linux reads /etc/os-release.
    # Any other OS is unsupported.
    #

    if OS == "Darwin":
        host_os_name = "Darwin"
        host_os_version = ""
    elif OS == "Linux":
        if not os.access("/etc/os-release", os.R_OK):
            log("Linux host missing /etc/os-release")
            sys.exit(1)

        #
        # Parse os-release NAME and VERSION_ID.
        # Connects to JSON: os_name == NAME, os_version == VERSION_ID major.
        # e.g. NAME="CentOS Stream" VERSION_ID="10" -> c10s
        #

        NAME = ""
        VERSION_ID = ""
        with open("/etc/os-release", "r") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                val = val.strip().strip('"').strip("'")
                if key == "NAME":
                    NAME = val
                elif key == "VERSION_ID":
                    VERSION_ID = val
        host_os_name = NAME if NAME else ""
        host_os_version = VERSION_ID.split(".")[0] if VERSION_ID else ""
    else:
        log("Unsupported uname OS: " + OS)
        sys.exit(1)

    CFG_OS_NAME = {}
    CFG_OS_VERSION = {}
    CONFIG_OS_KEY = ""

    #
    # Match host os_name/os_version under OS scope.
    # c10s uses ver_snapshot children; others match at OS leaf.
    # Fill package and AVD globals from read_json_build_conf.
    #

    with open(CONFIG_JSON, "r") as f:
        cfg_root = json.load(f)
    cfg = cfg_root["OS"]

    matched = None
    matched_snapshot = ""
    for key, node in cfg.items():
        if "ver_snapshot" in node:
            for snap_key, snap_node in node["ver_snapshot"].items():
                if str(snap_node.get("os_name", "")) == host_os_name and str(snap_node.get("os_version", "")) == host_os_version:
                    matched = key
                    matched_snapshot = snap_key
                    break
            if matched is not None:
                break
        elif str(node.get("os_name", "")) == host_os_name and str(node.get("os_version", "")) == host_os_version:
            matched = key
            break
    if matched is None:
        known = []
        for k, node in cfg.items():
            if "ver_snapshot" in node:
                for snap_key, snap_node in node["ver_snapshot"].items():
                    known.append(
                        str(k)
                        + "/"
                        + str(snap_key)
                        + "("
                        + str(snap_node.get("os_name"))
                        + "/"
                        + str(snap_node.get("os_version"))
                        + ")"
                    )
            else:
                known.append(
                    str(k) + "(" + str(node.get("os_name")) + "/" + str(node.get("os_version")) + ")"
                )
        raise SystemExit(
            "No config key matches host os_name="
            + repr(host_os_name)
            + " os_version="
            + repr(host_os_version)
            + ". Known: "
            + ", ".join(known)
        )

    c = read_json_build_conf(matched, matched_snapshot)
    CFG_OS_NAME[matched] = str(c.get("os_name", ""))
    CFG_OS_VERSION[matched] = str(c.get("os_version", ""))
    pkgs = c["packages"]

    CONFIG_OS_KEY = matched
    SETUP_VERSION = str(c["setup_version"])
    JDK_VERSION = str(pkgs["java_major"])
    CMDLINE_TOOLS_BUILD = str(c["cmdline_tools_build"])
    AVD_NAME = c["avd"]["name"]
    REACT_PROJ_NAME = c["avd"]["name"]
    os.environ["REACT_PROJ_NAME"] = REACT_PROJ_NAME
    AVD_DEVICE = c["avd"]["device"]
    AVD_SYSTEM_IMAGE = c["avd"]["system_image"]
    POD_INSTALL = "1" if pkgs.get("pod") else "0"
    DNF_PACKAGES = [str(x) for x in pkgs.get("dnf", [])]
    APT_PACKAGES = [str(x) for x in pkgs.get("apt", [])]
    PACMAN_PACKAGES = [str(x) for x in pkgs.get("pacman", [])]
    RPM_PACKAGES = [str(x) for x in pkgs.get("rpm", [])]
    PIP_PACKAGES = [str(x) for x in pkgs.get("pip", [])]
    SDK_PACKAGES = [str(x) for x in pkgs.get("sdk", [])]
    NPM_ENSURE_PACKAGES = [str(x) for x in pkgs.get("npm_ensure", [])]
    BREW_PACKAGES = [str(x) for x in pkgs.get("brew", [])]
    GEM_PACKAGES = [str(x) for x in pkgs.get("gem", [])]

    ios_ver = cfg_root["ios"]
    android_ver = cfg_root["android"]
    NPM_VERSIONS = {}
    NPM_VERSIONS.update(ios_ver["npm"])
    NPM_VERSIONS.update(android_ver["npm"])
    FOOJAY_VERSION = str(android_ver["foojay"])
    PLATFORM_TOOLS = str(android_ver["platform-tools"])

    #
    # Copy loaded ios and android npm versions into package.json.
    # Names stay in package.json. Version strings come only from this load.
    # engines.node is the loaded ios node value.
    #

    pkg_path = os.path.join(ROOT, "package.json")
    with open(pkg_path, "r") as f:
        pkg_doc = json.load(f)
    for section in ("dependencies", "devDependencies"):
        for name in pkg_doc[section]:
            pkg_doc[section][name] = NPM_VERSIONS[name]
    pkg_doc["engines"]["node"] = str(ios_ver["node"])
    with open(pkg_path, "w") as f:
        json.dump(pkg_doc, f, indent=2)
        f.write("\n")

    #
    # Copy loaded android versions into the gradle files.
    # Assignment keys stay in those files. Numbers come only from this load.
    # Wrapper, ndk, sdk, kotlin, and jsc are included.
    #

    gradle_path = os.path.join(ROOT, "android", "build.gradle")
    with open(gradle_path, "r") as f:
        gradle_text = f.read()
    gradle_text = re.sub(
        r'buildToolsVersion = "[^"]*"',
        'buildToolsVersion = "' + str(android_ver["buildToolsVersion"]) + '"',
        gradle_text,
        count=1,
    )
    gradle_text = re.sub(
        r"minSdkVersion = \d+",
        "minSdkVersion = " + str(android_ver["minSdkVersion"]),
        gradle_text,
        count=1,
    )
    gradle_text = re.sub(
        r"compileSdkVersion = \d+",
        "compileSdkVersion = " + str(android_ver["compileSdkVersion"]),
        gradle_text,
        count=1,
    )
    gradle_text = re.sub(
        r"targetSdkVersion = \d+",
        "targetSdkVersion = " + str(android_ver["targetSdkVersion"]),
        gradle_text,
        count=1,
    )
    gradle_text = re.sub(
        r'ndkVersion = "[^"]*"',
        'ndkVersion = "' + str(android_ver["ndk"]) + '"',
        gradle_text,
        count=1,
    )
    gradle_text = re.sub(
        r'kotlinVersion = "[^"]*"',
        'kotlinVersion = "' + str(android_ver["kotlin"]) + '"',
        gradle_text,
        count=1,
    )
    with open(gradle_path, "w") as f:
        f.write(gradle_text)

    #
    # Copy the loaded Gradle distribution version into the wrapper.
    # The zip name is the only version field in that properties file.
    # The number comes from android.gradle.
    #

    wrapper_path = os.path.join(ROOT, "android", "gradle", "wrapper", "gradle-wrapper.properties")
    with open(wrapper_path, "r") as f:
        wrapper_text = f.read()
    wrapper_text = re.sub(
        r"gradle-[0-9.]+-bin\.zip",
        "gradle-" + str(android_ver["gradle"]) + "-bin.zip",
        wrapper_text,
        count=1,
    )
    with open(wrapper_path, "w") as f:
        f.write(wrapper_text)

    #
    # Copy the loaded JSC coordinate into the app gradle file.
    # The def jscFlavor line is the version field.
    # The coordinate comes from android.jsc.
    #

    app_gradle_path = os.path.join(ROOT, "android", "app", "build.gradle")
    with open(app_gradle_path, "r") as f:
        app_gradle_text = f.read()
    app_gradle_text = re.sub(
        r"def jscFlavor = '[^']*'",
        "def jscFlavor = '" + str(android_ver["jsc"]) + "'",
        app_gradle_text,
        count=1,
    )
    with open(app_gradle_path, "w") as f:
        f.write(app_gradle_text)


    if "AVD_NAME_OVERRIDE" in os.environ:
        AVD_NAME = os.environ["AVD_NAME_OVERRIDE"]
    log(
        "Matched CONFIG_OS_KEY="
        + CONFIG_OS_KEY
        + " (os_name="
        + CFG_OS_NAME[CONFIG_OS_KEY]
        + " os_version="
        + CFG_OS_VERSION[CONFIG_OS_KEY]
        + " java_major="
        + JDK_VERSION
        + ")."
    )


#
# input:
#   None - no parameters
# output:
#   key - SETUP_VERSION|CONFIG_OS_KEY|lock_hash|pkg_hash string
#
def compute_setup_key():
    lock_hash = subprocess.check_output(
        ["cksum", os.path.join(ROOT, "package-lock.json")], text=True
    ).split()[0]
    pkg_hash = subprocess.check_output(
        ["cksum", os.path.join(ROOT, "package.json")], text=True
    ).split()[0]
    return SETUP_VERSION + "|" + CONFIG_OS_KEY + "|" + lock_hash + "|" + pkg_hash


# npm on Unix must install .bin as symlinks. Copied bins break packages whose
# entrypoint does require("./dist/...") (e.g. patch-package postinstall).
#
# input:
#   None - no parameters
# output:
#   healthy - True when .bin entries exist and are all symlinks
#
def npm_bin_links_healthy():
    bin_dir = os.path.join(ROOT, "node_modules", ".bin")
    found = 0
    if not os.path.isdir(os.path.join(ROOT, "node_modules")):
        return False
    if not os.path.isdir(bin_dir):
        return False

    #
    # Walk every entry under node_modules/.bin.
    # Require each existing entry to be a symlink.
    # Success only if at least one such entry was found.
    #

    for name in sorted(os.listdir(bin_dir)):
        f = os.path.join(bin_dir, name)
        if not (os.path.exists(f) or os.path.islink(f)):
            continue
        found = 1
        if not os.path.islink(f):
            return False
    return found == 1


#
# input:
#   None - no parameters
# output:
#   done - True when stamp, modules, env, bins, and key match
#
def is_setup_already_done():
    if not os.path.isfile(SETUP_STAMP_FILE):
        return False
    if not os.path.isdir(os.path.join(ROOT, "node_modules")):
        return False
    if not os.path.isfile(os.path.join(ROOT, ".setup.env")):
        return False
    if not npm_bin_links_healthy():
        return False

    #
    # On c9s/c10s, require specific node_modules packages present.
    # Then compare stamp file contents to compute_setup_key().
    # Mismatch means setup must run again.
    #

    if CONFIG_OS_KEY in ("c9s", "c10s"):
        for pkg in ("react-native-fs", "react-native-image-picker"):
            if not os.path.isdir(os.path.join(ROOT, "node_modules", pkg)):
                return False
    expected = compute_setup_key()
    with open(SETUP_STAMP_FILE, "r") as f:
        current = f.read().rstrip("\n")
    return current == expected


#
# input:
#   None - no parameters
# output:
#   None - writes SETUP_STAMP_FILE
#
def mark_setup_done():
    with open(SETUP_STAMP_FILE, "w") as f:
        f.write(compute_setup_key() + "\n")


# ONLY function that installs packages. Calls no other functions.
# JDK = normal dnf/apt/pacman entry (pinned name in JSON).
# One queue + one loop for every install kind.
#
# input:
#   None - no parameters
# output:
#   None - installs packages / configures host or exits
#
def install_linux_packages():
    global JAVA_HOME
    global ANDROID_HOME
    global ANDROID_SDK_ROOT

    print("[setup] Installing packages for " + CONFIG_OS_KEY + " (java_major=" + JDK_VERSION + ").")

    q_kind = []
    q_pkg = []
    pm = "none"
    pip_bin = ""
    tmp_zip = ""
    javac_path = ""
    major = ""
    candidate = ""
    avd_ok = 0

    if shutil.which("dnf"):
        pm = "dnf"
    elif shutil.which("apt-get"):
        pm = "apt"
    elif shutil.which("pacman"):
        pm = "pacman"

    #
    # Queue distro packages from the matched package manager lists.
    # rpm packages are queued only when ADB_INSTALL_MODE is rpm under dnf.
    # apt/pacman use their own JSON arrays.
    #

    if pm == "dnf":
        for pkg in DNF_PACKAGES:
            q_kind.append("dnf")
            q_pkg.append(pkg)
        if ADB_INSTALL_MODE == "rpm":
            for pkg in RPM_PACKAGES:
                q_kind.append("dnf")
                q_pkg.append(pkg)
    elif pm == "apt":
        for pkg in APT_PACKAGES:
            q_kind.append("apt")
            q_pkg.append(pkg)
    elif pm == "pacman":
        for pkg in PACMAN_PACKAGES:
            q_kind.append("pacman")
            q_pkg.append(pkg)

    for pkg in PIP_PACKAGES:
        if not pkg:
            continue
        q_kind.append("pip")
        q_pkg.append(pkg)
    for pkg in BREW_PACKAGES:
        q_kind.append("brew")
        q_pkg.append(pkg)

    #
    # Queue Android cmdline/sdk work for c9s/c10s.
    # Always queue npm_install, npm_ensure, gem, and optional pod.
    # apt update / brew update run before the install loop when needed.
    #

    if CONFIG_OS_KEY in ("c9s", "c10s"):
        q_kind.append("cmdline")
        q_pkg.append(CMDLINE_TOOLS_BUILD)
        if ADB_INSTALL_MODE == "zip":
            q_kind.append("sdk")
            q_pkg.append(PLATFORM_TOOLS)
        for pkg in SDK_PACKAGES:
            q_kind.append("sdk")
            q_pkg.append(pkg)

    q_kind.append("npm_install")
    q_pkg.append(".")
    for pkg in NPM_ENSURE_PACKAGES:
        q_kind.append("npm_ensure")
        q_pkg.append(pkg)
    for pkg in GEM_PACKAGES:
        q_kind.append("gem")
        q_pkg.append(pkg)
    if POD_INSTALL == "1":
        q_kind.append("pod")
        q_pkg.append("ios")

    if pm == "apt":
        cmd = ["apt-get", "update", "-y"]
        if shutil.which("sudo") and SUDO_PW:
            cmd = ["sudo", "-S", "-p", ""] + cmd
        elif shutil.which("sudo"):
            cmd = ["sudo"] + cmd
        subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
    if len(BREW_PACKAGES) > 0:
        if not shutil.which("brew"):
            print("[setup] Homebrew not found. Install from https://brew.sh")
            sys.exit(1)
        subprocess.check_call(["brew", "update"])

    for i in range(len(q_kind)):
        kind = q_kind[i]
        pkg = q_pkg[i]
        print("[setup] install[" + kind + "]: " + pkg)

        #
        # Dispatch one queued install kind/package pair.
        # Mirrors the bash case arms for package managers and tooling.
        # Unknown kinds exit with status 1.
        #

        if kind == "dnf":
            cmd = ["dnf", "install", "-y", "--setopt=skip_if_unavailable=True", pkg]
            if shutil.which("sudo") and SUDO_PW:
                cmd = ["sudo", "-S", "-p", ""] + cmd
            elif shutil.which("sudo"):
                cmd = ["sudo"] + cmd
            subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
        elif kind == "apt":
            cmd = ["apt-get", "install", "-y", pkg]
            if shutil.which("sudo") and SUDO_PW:
                cmd = ["sudo", "-S", "-p", ""] + cmd
            elif shutil.which("sudo"):
                cmd = ["sudo"] + cmd
            subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
        elif kind == "pacman":
            cmd = ["pacman", "-Sy", "--noconfirm", pkg]
            if shutil.which("sudo") and SUDO_PW:
                cmd = ["sudo", "-S", "-p", ""] + cmd
            elif shutil.which("sudo"):
                cmd = ["sudo"] + cmd
            subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
        elif kind == "pip":
            pip_bin = shutil.which("pip3") or shutil.which("pip") or ""
            if pip_bin == "":
                print("[setup] pip/pip3 not found")
                sys.exit(1)
            subprocess.check_call([pip_bin, "install", "--user", pkg])
        elif kind == "brew":
            subprocess.check_call(["brew", "install", pkg])
        elif kind == "cmdline":
            os.makedirs(os.path.join(ANDROID_HOME, "cmdline-tools"), exist_ok=True)
            sdkmanager_bin = os.path.join(
                ANDROID_HOME, "cmdline-tools", "latest", "bin", "sdkmanager"
            )
            if not os.access(sdkmanager_bin, os.X_OK):
                tmp_zip = os.path.join(ROOT, ".android-cmdline-tools.zip")
                url = (
                    "https://dl.google.com/android/repository/"
                    + "commandlinetools-linux-"
                    + pkg
                    + "_latest.zip"
                )
                subprocess.check_call(["curl", "-L", "-o", tmp_zip, url])
                subprocess.check_call(
                    ["unzip", "-o", tmp_zip, "-d", os.path.join(ANDROID_HOME, "cmdline-tools")]
                )
                if os.path.isfile(tmp_zip):
                    os.remove(tmp_zip)
                nested = os.path.join(ANDROID_HOME, "cmdline-tools", "cmdline-tools")
                latest = os.path.join(ANDROID_HOME, "cmdline-tools", "latest")
                if os.path.isdir(nested):
                    if os.path.isdir(latest):
                        shutil.rmtree(latest)
                    os.rename(nested, latest)
            os.environ["ANDROID_HOME"] = ANDROID_HOME
            os.environ["ANDROID_SDK_ROOT"] = ANDROID_SDK_ROOT
            os.environ["PATH"] = (
                ANDROID_HOME
                + "/cmdline-tools/latest/bin:"
                + ANDROID_HOME
                + "/emulator:"
                + os.environ.get("PATH", "")
            )
            subprocess.run(
                ["sdkmanager", "--licenses"],
                input="y\n" * 200,
                text=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        elif kind == "sdk":
            # sdkmanager uses CR progress frames; collapse to LF and drop bar spam.
            proc = subprocess.Popen(
                ["sdkmanager", pkg],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            out, _ = proc.communicate()
            for line in out.replace("\r", "\n").split("\n"):
                if re.match(r"^\[.*%[ ]", line):
                    continue
                if line.strip():
                    print(line)
        elif kind == "npm_install":
            bin_path = os.path.join(ROOT, "node_modules", ".bin")
            if os.path.isdir(bin_path):
                shutil.rmtree(bin_path)
            if os.path.isdir(os.path.join(ROOT, "node_modules")) and not npm_bin_links_healthy():
                log(
                    "Broken node_modules/.bin detected (non-symlink bins); "
                    + "removing so npm can recreate links."
                )
                if os.path.isdir(bin_path):
                    shutil.rmtree(bin_path)
            subprocess.check_call(["npm", "install"], cwd=ROOT)
            if not npm_bin_links_healthy():
                log("npm install left broken .bin links; wiping node_modules and retrying.")
                shutil.rmtree(os.path.join(ROOT, "node_modules"))
                subprocess.check_call(["npm", "install"], cwd=ROOT)
            if not npm_bin_links_healthy():
                log(
                    "Failed to create symlink-based node_modules/.bin "
                    + "(required for patch-package)."
                )
                sys.exit(1)
        elif kind == "npm_ensure":
            if not os.path.isdir(os.path.join(ROOT, "node_modules", pkg)):

                #
                # Install the ensured package at the loaded version.
                # The version string was stored by load_config.
                # The package name is the node_modules directory name.
                #

                subprocess.check_call(
                    ["npm", "install", pkg + "@" + NPM_VERSIONS[pkg]], cwd=ROOT
                )
        elif kind == "gem":
            subprocess.run(["gem", "install", pkg, "--user-install"], check=False)
        elif kind == "pod":
            subprocess.check_call(["bundle", "install"], cwd=os.path.join(ROOT, "ios"))
            subprocess.check_call(
                ["bundle", "exec", "pod", "install"], cwd=os.path.join(ROOT, "ios")
            )
        else:
            print("[setup] Unknown install kind: " + kind)
            sys.exit(1)

    if ADB_INSTALL_MODE == "rpm" and not shutil.which("adb"):
        print("[setup] RPM mode: adb not on PATH after install.")
        sys.exit(1)

    #
    # Post-queue host setup for darwin vs c9s/c10s.
    # darwin: python shim + xcodebuild checks.
    # c9s/c10s: JAVA_HOME, AVD create/patch, adb/emulator links.
    #

    if CONFIG_OS_KEY == "darwin":
        if not shutil.which("python") and shutil.which("python3"):
            local_bin = os.path.join(os.environ["HOME"], ".local", "bin")
            os.makedirs(local_bin, exist_ok=True)
            link = os.path.join(local_bin, "python")
            if os.path.lexists(link):
                os.remove(link)
            os.symlink(shutil.which("python3"), link)
            os.environ["PATH"] = local_bin + ":" + os.environ.get("PATH", "")
        if not shutil.which("xcodebuild"):
            print(
                "[setup] Xcode is required for iOS. Install Xcode from App Store, "
                + "open once, then re-run setup.sh."
            )
            sys.exit(1)
        if subprocess.run(
            ["xcodebuild", "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode != 0:
            xcode_dev = "/Applications/Xcode.app/Contents/Developer"
            if os.path.isdir(xcode_dev):
                print("[setup] Switching xcode-select to " + xcode_dev + ".")
                cmd = ["xcode-select", "-s", xcode_dev]
                if shutil.which("sudo") and SUDO_PW:
                    cmd = ["sudo", "-S", "-p", ""] + cmd
                elif shutil.which("sudo"):
                    cmd = ["sudo"] + cmd
                subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
            else:
                print("[setup] Xcode.app not found at /Applications/Xcode.app.")
                sys.exit(1)
        if subprocess.run(
            ["xcodebuild", "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode != 0:
            print("[setup] xcodebuild still cannot report a version.")
            sys.exit(1)
    elif CONFIG_OS_KEY in ("c9s", "c10s"):

        #
        # Resolve JAVA_HOME and enforce java_major for Linux Android hosts.
        # Create or detect AVD, patch GPU settings, link adb/emulator.
        # Fail if required JDK or AVD creation cannot be completed.
        #

        if (not os.environ.get("JAVA_HOME")) or (
            not os.access(
                os.path.join(os.environ.get("JAVA_HOME", ""), "bin", "javac"), os.X_OK
            )
        ):
            javac_path = shutil.which("javac") or ""
            if javac_path == "":
                print("[setup] javac not found")
                sys.exit(1)
            JAVA_HOME = os.path.dirname(os.path.dirname(os.path.realpath(javac_path)))
            os.environ["JAVA_HOME"] = JAVA_HOME
        else:
            JAVA_HOME = os.environ["JAVA_HOME"]
        ver_out = subprocess.check_output(
            [os.path.join(JAVA_HOME, "bin", "javac"), "-version"],
            stderr=subprocess.STDOUT,
            text=True,
        ).strip()
        major = re.sub(r".* ([0-9]+).*", r"\1", ver_out, count=1)
        if major != JDK_VERSION:
            candidates = [f"/usr/lib/jvm/java-{JDK_VERSION}-openjdk"]
            candidates.extend(sorted(glob.glob(f"/usr/lib/jvm/java-{JDK_VERSION}-openjdk-*")))
            candidates.append(f"/usr/lib/jvm/java-{JDK_VERSION}")
            candidates.extend(sorted(glob.glob(f"/usr/lib/jvm/jdk-{JDK_VERSION}*")))
            for candidate in candidates:
                if os.access(os.path.join(candidate, "bin", "javac"), os.X_OK):
                    JAVA_HOME = candidate
                    os.environ["JAVA_HOME"] = JAVA_HOME
                    ver_out = subprocess.check_output(
                        [os.path.join(JAVA_HOME, "bin", "javac"), "-version"],
                        stderr=subprocess.STDOUT,
                        text=True,
                    ).strip()
                    major = re.sub(r".* ([0-9]+).*", r"\1", ver_out, count=1)
                    break
        if major != JDK_VERSION:
            print(
                "[setup] java_major "
                + JDK_VERSION
                + " required; found "
                + (major if major else "unknown")
            )
            sys.exit(1)
        os.environ["PATH"] = JAVA_HOME + "/bin:" + os.environ.get("PATH", "")

        avd_ok = 0
        avd_ini = os.path.join(os.environ["HOME"], ".android", "avd", AVD_NAME + ".ini")
        if os.path.isfile(avd_ini):
            avd_ok = 1
        elif os.access(os.path.join(ANDROID_HOME, "emulator", "emulator"), os.X_OK):
            listed = subprocess.run(
                [os.path.join(ANDROID_HOME, "emulator", "emulator"), "-list-avds"],
                capture_output=True,
                text=True,
            )
            if listed.returncode == 0 and AVD_NAME in listed.stdout.splitlines():
                avd_ok = 1
        elif shutil.which("emulator"):
            listed = subprocess.run(
                ["emulator", "-list-avds"],
                capture_output=True,
                text=True,
            )
            if listed.returncode == 0 and AVD_NAME in listed.stdout.splitlines():
                avd_ok = 1
        if avd_ok == 0:
            print("[setup] Creating AVD " + AVD_NAME)
            created = subprocess.run(
                [
                    "avdmanager",
                    "create",
                    "avd",
                    "-n",
                    AVD_NAME,
                    "-k",
                    AVD_SYSTEM_IMAGE,
                    "-d",
                    AVD_DEVICE,
                ],
                input="no\n",
                text=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if created.returncode != 0 and not os.path.isfile(avd_ini):
                print("[setup] Failed to create AVD " + AVD_NAME)
                sys.exit(1)
        else:
            print("[setup] AVD " + AVD_NAME + " already present.")

        config_ini = os.path.join(
            os.environ["HOME"], ".android", "avd", AVD_NAME + ".avd", "config.ini"
        )
        if os.path.isfile(config_ini):
            with open(config_ini, "r") as f:
                text = f.read()
            text = re.sub(
                r"^hw\.gpu\.enabled = .*",
                "hw.gpu.enabled = yes",
                text,
                flags=re.M,
            )
            text = re.sub(
                r"^hw\.gpu\.mode = .*",
                "hw.gpu.mode = swiftshader",
                text,
                flags=re.M,
            )
            with open(config_ini, "w") as f:
                f.write(text)

        adb_src = os.path.join(ANDROID_HOME, "platform-tools", "adb")
        if os.access(adb_src, os.X_OK):
            cmd = ["ln", "-sfn", adb_src, "/usr/bin/adb"]
            if shutil.which("sudo") and SUDO_PW:
                cmd = ["sudo", "-S", "-p", ""] + cmd
            elif shutil.which("sudo"):
                cmd = ["sudo"] + cmd
            subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)
        emu_src = os.path.join(ANDROID_HOME, "emulator", "emulator")
        if os.access(emu_src, os.X_OK):
            cmd = ["ln", "-sfn", emu_src, "/usr/bin/emulator"]
            if shutil.which("sudo") and SUDO_PW:
                cmd = ["sudo", "-S", "-p", ""] + cmd
            elif shutil.which("sudo"):
                cmd = ["sudo"] + cmd
            subprocess.run(cmd, input=(SUDO_PW + b"\n") if cmd[:2] == ["sudo", "-S"] else None, check=True)


#
# input:
#   None - no parameters
# output:
#   None - writes ROOT/.setup.env
#
def write_env_file():
    global JAVA_HOME
    if CONFIG_OS_KEY == "darwin":

        #
        # Apple host skips Android SDK exports.
        # Write PATH shim for python / homebrew only.
        # Then return without JAVA_HOME setup.
        #

        with open(os.path.join(ROOT, ".setup.env"), "w") as f:
            f.write(
                "# Apple host (Darwin): Android SDK setup skipped.\n"
                "# ~/.local/bin: python shim for build.sh job_ios\n"
                'export PATH="${HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"\n'
                'export REACT_PROJ_NAME="' + REACT_PROJ_NAME + '"\n'
            )
        log(
            "Wrote Apple/iOS environment exports to "
            + ROOT
            + "/.setup.env (Android skipped)."
        )
        return

    #
    # Resolve JAVA_HOME on skip and full setup paths.
    # Skip path never enters install_linux_packages.
    # Enforce JDK_VERSION before writing .setup.env.
    #

    if (not os.environ.get("JAVA_HOME")) or (
        not os.access(
            os.path.join(os.environ.get("JAVA_HOME", ""), "bin", "javac"), os.X_OK
        )
    ):
        javac_path = shutil.which("javac") or ""
        if javac_path == "":
            print("[setup] javac not found")
            sys.exit(1)
        JAVA_HOME = os.path.dirname(os.path.dirname(os.path.realpath(javac_path)))
        os.environ["JAVA_HOME"] = JAVA_HOME
    else:
        JAVA_HOME = os.environ["JAVA_HOME"]
    ver_out = subprocess.check_output(
        [os.path.join(JAVA_HOME, "bin", "javac"), "-version"],
        stderr=subprocess.STDOUT,
        text=True,
    ).strip()
    major = re.sub(r".* ([0-9]+).*", r"\1", ver_out, count=1)
    if major != JDK_VERSION:
        candidates = [f"/usr/lib/jvm/java-{JDK_VERSION}-openjdk"]
        candidates.extend(sorted(glob.glob(f"/usr/lib/jvm/java-{JDK_VERSION}-openjdk-*")))
        candidates.append(f"/usr/lib/jvm/java-{JDK_VERSION}")
        candidates.extend(sorted(glob.glob(f"/usr/lib/jvm/jdk-{JDK_VERSION}*")))
        for candidate in candidates:
            if os.access(os.path.join(candidate, "bin", "javac"), os.X_OK):
                JAVA_HOME = candidate
                os.environ["JAVA_HOME"] = JAVA_HOME
                ver_out = subprocess.check_output(
                    [os.path.join(JAVA_HOME, "bin", "javac"), "-version"],
                    stderr=subprocess.STDOUT,
                    text=True,
                ).strip()
                major = re.sub(r".* ([0-9]+).*", r"\1", ver_out, count=1)
                break
    if major != JDK_VERSION:
        print(
            "[setup] java_major "
            + JDK_VERSION
            + " required; found "
            + (major if major else "unknown")
        )
        sys.exit(1)
    os.environ["PATH"] = JAVA_HOME + "/bin:" + os.environ.get("PATH", "")

    with open(os.path.join(ROOT, ".setup.env"), "w") as f:
        f.write('export ANDROID_HOME="' + ANDROID_HOME + '"\n')
        f.write('export ANDROID_SDK_ROOT="' + ANDROID_SDK_ROOT + '"\n')
        f.write('export JAVA_HOME="' + JAVA_HOME + '"\n')
        f.write('export REACT_PROJ_NAME="' + REACT_PROJ_NAME + '"\n')
    if ADB_INSTALL_MODE == "zip":
        with open(os.path.join(ROOT, ".setup.env"), "a") as f:
            f.write(
                'export PATH="$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:'
                '$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"\n'
            )
    else:
        with open(os.path.join(ROOT, ".setup.env"), "a") as f:
            f.write(
                'export PATH="$JAVA_HOME/bin:$ANDROID_HOME/emulator:'
                '$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"\n'
            )
    log("Wrote environment exports to " + ROOT + "/.setup.env")


#
# input:
#   None - no parameters
# output:
#   None - patches settings.gradle.kts in place or no-ops
#
def patch_react_native_foojay_resolver():
    settings_file = os.path.join(
        ROOT, "node_modules", "@react-native", "gradle-plugin", "settings.gradle.kts"
    )

    if not os.path.isfile(settings_file):
        return
    with open(settings_file, "r") as f:
        text = f.read()
    if not re.search(r"org\.gradle\.toolchains\.foojay-resolver-convention", text):
        return

    version = FOOJAY_VERSION
    if version is None:
        sys.exit(1)
    log("Using Foojay resolver release " + version + ".")

    #
    # Replace the Foojay convention plugin version string in place.
    # Keep surrounding id("...").version("...") syntax intact.
    # Write the updated settings file back to disk.
    #

    text = re.sub(
        r'(id\("org\.gradle\.toolchains\.foojay-resolver-convention"\)\.version\(")[^"]+("\))',
        r"\g<1>" + version + r"\g<2>",
        text,
    )
    with open(settings_file, "w") as f:
        f.write(text)


#
# input:
#   None - no parameters
# output:
#   None - patches sqlite android gradle files or no-ops
#
def patch_sqlite_gradle_jcenter():
    for f in (
        os.path.join(
            ROOT,
            "node_modules",
            "react-native-sqlite-storage",
            "platforms",
            "android",
            "build.gradle",
        ),
        os.path.join(
            ROOT,
            "node_modules",
            "react-native-sqlite-storage",
            "platforms",
            "android-native",
            "build.gradle",
        ),
    ):
        if not os.path.isfile(f):
            continue
        with open(f, "r") as fh:
            text = fh.read()
        if re.search(r"jcenter\(\)", text):
            log("Patching " + f[len(ROOT) + 1 :] + " jcenter() -> mavenCentral().")
            text = re.sub(r"jcenter\(\)", "mavenCentral()", text)
            with open(f, "w") as fh:
                fh.write(text)


#
# input:
#   None - no parameters
# output:
#   None - patches react-native.config.js or no-ops
#
def patch_sqlite_rn_config():
    cfg = os.path.join(
        ROOT, "node_modules", "react-native-sqlite-storage", "react-native.config.js"
    )
    if not os.path.isfile(cfg):
        return
    with open(cfg, "r") as f:
        text = f.read()
    if re.search(r"project: '\./platforms/ios/SQLite\.xcodeproj'", text):
        log(
            "Patching react-native-sqlite-storage react-native.config.js "
            + "ios.project -> ios: {}."
        )
        text = re.sub(
            r"ios:\s*\{\s*project:\s*'\./platforms/ios/SQLite\.xcodeproj'\s*\}",
            "ios: {}",
            text,
            flags=re.S,
        )
        with open(cfg, "w") as f:
            f.write(text)

#
# input:
#   args - CLI arguments forwarded to parse_setup_args
# output:
#   None - runs full setup or skip path
#
def main(*args):
    parse_setup_args(*args)
    load_config()
    log(
        "Starting setup for "
        + CONFIG_OS_KEY
        + " with adb mode: "
        + ADB_INSTALL_MODE
        + "."
    )

    #
    # Skip reinstall when FORCE_SETUP is not 1 and stamp is current.
    # Still refresh env + patches, then return.
    # Otherwise install packages for c9s/c10s/darwin and mark done.
    #

    if FORCE_SETUP != "1" and is_setup_already_done():
        log("Setup already completed for current lockfile/OS. Skipping installs.")
        write_env_file()
        patch_react_native_foojay_resolver()
        patch_sqlite_gradle_jcenter()
        patch_sqlite_rn_config()
        log("Setup skip complete.")
        return

    if CONFIG_OS_KEY in ("c9s", "c10s", "darwin"):
        install_linux_packages()
    else:
        log("Unhandled CONFIG_OS_KEY=" + CONFIG_OS_KEY)
        sys.exit(1)

    patch_react_native_foojay_resolver()
    patch_sqlite_gradle_jcenter()
    patch_sqlite_rn_config()
    write_env_file()
    mark_setup_done()

    log("Setup complete.")
    log("Next step: source " + ROOT + "/.setup.env")
    log("Then run: ./buildwrapper.sh")


#
# input:
#   None - no parameters
# output:
#   None - nothing returned to the caller
#
def setup_summary():
    #
    # Print setup success or failure from stamp state.
    # Collect installed package rows by type from config lists.
    # Print a table of type, version, and pinned-or-latest.
    #

    if is_setup_already_done():
        print("[setup] Setup summary: success")
    else:
        print("[setup] Setup summary: failure")

    entries = []

    #
    # Queue the same install kinds used by install_linux_packages.
    # Distro packages follow the host package manager.
    # pip/brew/sdk/npm/gem follow the matched OS config lists.
    #

    if shutil.which("dnf"):
        for pkg in DNF_PACKAGES:
            entries.append(("dnf", pkg))
        if ADB_INSTALL_MODE == "rpm":
            for pkg in RPM_PACKAGES:
                entries.append(("dnf", pkg))
    elif shutil.which("apt-get"):
        for pkg in APT_PACKAGES:
            entries.append(("apt", pkg))
    elif shutil.which("pacman"):
        for pkg in PACMAN_PACKAGES:
            entries.append(("pacman", pkg))
    for pkg in PIP_PACKAGES:
        if not pkg:
            continue
        entries.append(("pip", pkg))
    for pkg in BREW_PACKAGES:
        entries.append(("brew", pkg))
    if CONFIG_OS_KEY in ("c9s", "c10s"):
        for pkg in SDK_PACKAGES:
            entries.append(("sdk", pkg))
    for pkg in NPM_ENSURE_PACKAGES:
        entries.append(("npm", pkg))
    for pkg in GEM_PACKAGES:
        entries.append(("gem", pkg))

    print("%-48s %-24s %s" % ("TYPE", "VERSION", "PINNED/LATEST"))

    for kind, pkg in entries:
        ver = "?"
        pin = "latest"
        row_type = kind + "/" + pkg

        #
        # Resolve installed version per package type.
        # Mark pinned when the config string embeds a version.
        # Fall back to not-installed / unknown when queries fail.
        #

        if re.search(r"[=<>~!@]|;\d|[0-9]+\.[0-9]+|-\d+-", pkg) or re.search(
            r"android-\d+", pkg
        ):
            pin = "pinned"

        match kind:

            #
            # Resolve installed version per package type.
            # Mark pinned when the config string embeds a version.
            # Fall back to not-installed / unknown when queries fail.
            #

            case "dnf":
                try:
                    ver = subprocess.check_output(
                        ["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", pkg],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip()
                except Exception:
                    ver = "not installed"
            case "apt":
                try:
                    ver = subprocess.check_output(
                        ["dpkg-query", "-W", "-f=${Version}", pkg],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip()
                except Exception:
                    ver = "not installed"
            case "pacman":
                try:
                    ver = subprocess.check_output(
                        ["pacman", "-Q", pkg],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip().split()[-1]
                except Exception:
                    ver = "not installed"
            case "pip":
                pip_bin = shutil.which("pip3") or shutil.which("pip") or ""
                name = re.split(r"[=<>!~]", pkg, maxsplit=1)[0].strip()
                if pip_bin == "":
                    ver = "not installed"
                else:
                    try:
                        out = subprocess.check_output(
                            [pip_bin, "show", name],
                            text=True,
                            stderr=subprocess.DEVNULL,
                        )
                        m = re.search(r"^Version:\s*(.+)$", out, re.M)
                        ver = m.group(1).strip() if m else "unknown"
                    except Exception:
                        ver = "not installed"
            case "brew":
                try:
                    out = subprocess.check_output(
                        ["brew", "list", "--versions", pkg],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip()
                    ver = out.split(None, 1)[1] if " " in out else out
                except Exception:
                    ver = "not installed"
            case "sdk":
                ver = pkg
            case "npm":
                pkg_json = os.path.join(ROOT, "node_modules", pkg, "package.json")
                if os.path.isfile(pkg_json):
                    try:
                        with open(pkg_json, "r") as f:
                            ver = str(json.load(f).get("version", "unknown"))
                    except Exception:
                        ver = "unknown"
                else:
                    ver = "not installed"
            case "gem":
                try:
                    out = subprocess.check_output(
                        ["gem", "list", "-e", pkg, "-l"],
                        text=True,
                        stderr=subprocess.DEVNULL,
                    ).strip()
                    m = re.search(r"\(([^)]+)\)", out)
                    ver = m.group(1) if m else "unknown"
                except Exception:
                    ver = "not installed"
        print("%-48s %-24s %s" % (row_type, ver, pin))


#
# /tmp/sudo_pw.aes is read when it exists.
# --sudo=<pw> is used only when that file is missing.
# No password leaves SUDO_PW empty and does not call sudo -S.
#

SUDO_PW = b""
_kept = [sys.argv[0]]
for _a in sys.argv[1:]:
    if _a.startswith("--sudo="):
        SUDO_PW = _a[len("--sudo=") :].encode()
    else:
        _kept.append(_a)
sys.argv = _kept
if os.path.isfile("/tmp/sudo_pw.aes"):
    SUDO_PW = subprocess.check_output(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-pass", "pass:", "-in", "/tmp/sudo_pw.aes"])
if SUDO_PW:
    subprocess.run(["sudo", "-S", "-p", "", "-v"], input=SUDO_PW + b"\n", check=True)

main(*sys.argv[1:])
