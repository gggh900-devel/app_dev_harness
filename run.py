#!/usr/bin/env python3

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

PLATFORM = "auto"
EMU_REQUESTED = 0
EMU_GPU = ""
MOUNT_HOST_PATH = ""
MOUNT_SIZE = ""
MOUNT_SIZE_NORM = ""
MOUNT_SDCARD_IMG = ""

# Source .setup.env into this process the same way bash source does
# Runs a bash snippet that prints KEY=VALUE after sourcing
# Then applies each KEY into os.environ

if os.path.isfile(os.path.join(ROOT, ".setup.env")):
    env_blob = subprocess.check_output(
        [
            "bash",
            "-c",
            'set -a; source "$1"; set +a; env -0',
            "bash",
            os.path.join(ROOT, ".setup.env"),
        ]
    )
    for entry in env_blob.split(b"\0"):
        if not entry or b"=" not in entry:
            continue
        k, _, v = entry.partition(b"=")
        os.environ[k.decode()] = v.decode()

#
# /tmp/sudo_pw.aes is reused when it already exists.
# --sudo=<pw> is encrypted to that file only when it is missing.
# sudo -S -v reads the decrypted password so later sudo does not prompt.
#

SUDO_PW = ""
_kept = [sys.argv[0]]
for _a in sys.argv[1:]:
    if _a.startswith("--sudo="):
        SUDO_PW = _a[len("--sudo=") :]
    else:
        _kept.append(_a)
sys.argv = _kept
if not os.path.isfile("/tmp/sudo_pw.aes"):
    subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-pass", "pass:", "-out", "/tmp/sudo_pw.aes"], input=SUDO_PW.encode(), check=True)
SUDO_PW = subprocess.check_output(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-pass", "pass:", "-in", "/tmp/sudo_pw.aes"])
subprocess.run(["sudo", "-S", "-p", "", "-v"], input=SUDO_PW + b"\n", check=True)

while len(sys.argv) > 1:
    if sys.argv[1] in ("auto", "android", "ios"):
        PLATFORM = sys.argv[1]
        del sys.argv[1]
    elif sys.argv[1] == "--emu":
        EMU_REQUESTED = 1
        EMU_GPU = "swiftshader_indirect"
        del sys.argv[1]
    elif sys.argv[1].startswith("--emu="):

        # Parse --emu=<gpu> with the same case arms as run.sh
        # Sets EMU_REQUESTED=1 and EMU_GPU; exits on unsupported values
        # Supported: auto|host|software|lavapipe|swiftshader|swangle

        EMU_REQUESTED = 1
        if sys.argv[1][len("--emu=") :] == "auto":
            EMU_GPU = "auto"
        elif sys.argv[1][len("--emu=") :] == "host":
            EMU_GPU = "host"
        elif sys.argv[1][len("--emu=") :] == "software":
            EMU_GPU = "software"
        elif sys.argv[1][len("--emu=") :] == "lavapipe":
            EMU_GPU = "lavapipe"
        elif sys.argv[1][len("--emu=") :] == "swiftshader":
            EMU_GPU = "swiftshader_indirect"
        elif sys.argv[1][len("--emu=") :] == "swangle":
            EMU_GPU = "swangle"
        else:
            print(
                "Unsupported --emu value: %s (supported: auto|host|software|lavapipe|swiftshader|swangle)"
                % sys.argv[1][len("--emu=") :]
            )
            sys.exit(1)
        del sys.argv[1]
    elif sys.argv[1].startswith("--mount="):
        MOUNT_HOST_PATH = sys.argv[1][len("--mount=") :]
        del sys.argv[1]
    elif sys.argv[1].startswith("--mount_size="):
        MOUNT_SIZE = sys.argv[1][len("--mount_size=") :]
        del sys.argv[1]
    elif sys.argv[1] in ("--help", "-h"):
        print(
            """Usage: ./run.py [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]

  auto|android|ios   Platform (default: auto)
  --emu              Force Android emulator with SwiftShader GPU
  --emu=<gpu>        Force emulator; <gpu>: auto|host|software|lavapipe|swiftshader|swangle
  --mount=<host_path>
                     adb push host dir into emulator at /mnt/host (requires --emu)
  --mount_size=<size>
                     Dedicated SD-card size for /mnt/host (e.g. 64G, 512M, 64GB); requires --mount
  --help, -h         Show this help

Without --emu, Android prefers a USB device, then falls back to the emulator."""
        )
        sys.exit(0)
    else:
        print(
            "Usage: %s [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]"
            % sys.argv[0]
        )
        sys.exit(1)

if MOUNT_HOST_PATH != "":
    # Bash does not expand ~ in --mount=~/... or --mount="~/..."
    if MOUNT_HOST_PATH.startswith("~"):
        MOUNT_HOST_PATH = os.environ["HOME"] + MOUNT_HOST_PATH[1:]
if MOUNT_HOST_PATH != "" and EMU_REQUESTED != 1:
    print("--mount requires --emu")
    sys.exit(1)
if MOUNT_HOST_PATH != "" and not os.path.isdir(MOUNT_HOST_PATH):
    print("--mount path is not a directory: %s" % MOUNT_HOST_PATH)
    sys.exit(1)
if MOUNT_SIZE != "" and MOUNT_HOST_PATH == "":
    print("--mount_size requires --mount")
    sys.exit(1)
if MOUNT_SIZE != "" and EMU_REQUESTED != 1:
    print("--mount_size requires --emu")
    sys.exit(1)
if MOUNT_SIZE != "":
    if MOUNT_SIZE.endswith("GB"):
        MOUNT_SIZE_NORM = MOUNT_SIZE[: -len("GB")] + "G"
    elif MOUNT_SIZE.endswith("MB"):
        MOUNT_SIZE_NORM = MOUNT_SIZE[: -len("MB")] + "M"
    elif MOUNT_SIZE.endswith("G") or MOUNT_SIZE.endswith("M"):
        MOUNT_SIZE_NORM = MOUNT_SIZE
    else:
        print(
            "Unsupported --mount_size: %s (use e.g. 64G, 512M, 64GB, 512MB)"
            % MOUNT_SIZE
        )
        sys.exit(1)
    if not re.match(r"^[0-9]+[MG]$", MOUNT_SIZE_NORM):
        print(
            "Unsupported --mount_size: %s (use e.g. 64G, 512M, 64GB, 512MB)"
            % MOUNT_SIZE
        )
        sys.exit(1)
    MOUNT_SDCARD_IMG = "/tmp/%s_mount_%s.img" % (os.environ["REACT_PROJ_NAME"], MOUNT_SIZE_NORM)

AVD_NAME = os.environ["AVD_NAME"] if "AVD_NAME" in os.environ else os.environ["REACT_PROJ_NAME"]
ANDROID_PKG = (
    os.environ["ANDROID_PKG"] if "ANDROID_PKG" in os.environ else "com." + os.environ["REACT_PROJ_NAME"]
)
ANDROID_ACTIVITY = (
    os.environ["ANDROID_ACTIVITY"] if "ANDROID_ACTIVITY" in os.environ else ".MainActivity"
)


# input:
# output:
#   bool: True when uname -s is Darwin
def is_apple_host():
    return subprocess.check_output(["uname", "-s"], text=True).strip() == "Darwin"


# input:
# output:
def ensure_android_env():
    if os.path.isfile(os.path.join(ROOT, ".setup.env")):

        # Source .setup.env into this process the same way bash source does
        # Runs a bash snippet that dumps env -0 after sourcing
        # Then applies each KEY into os.environ

        env_blob = subprocess.check_output(
            [
                "bash",
                "-c",
                'set -a; source "$1"; set +a; env -0',
                "bash",
                os.path.join(ROOT, ".setup.env"),
            ]
        )
        for entry in env_blob.split(b"\0"):
            if not entry or b"=" not in entry:
                continue
            k, _, v = entry.partition(b"=")
            os.environ[k.decode()] = v.decode()
    os.environ["ANDROID_HOME"] = (
        os.environ["ANDROID_HOME"]
        if "ANDROID_HOME" in os.environ
        else os.path.join(os.environ["HOME"], "Android", "Sdk")
    )
    os.environ["ANDROID_SDK_ROOT"] = (
        os.environ["ANDROID_SDK_ROOT"]
        if "ANDROID_SDK_ROOT" in os.environ
        else os.environ["ANDROID_HOME"]
    )
    os.environ["PATH"] = (
        os.path.join(os.environ["ANDROID_HOME"], "platform-tools")
        + os.pathsep
        + os.path.join(os.environ["ANDROID_HOME"], "emulator")
        + os.pathsep
        + os.environ["PATH"]
    )


# input:
# output:
def start_android_emulator_if_needed():
    if (
        subprocess.run(
            [
                "bash",
                "-c",
                'adb devices | awk \'NR>1 && $2=="device"{found=1} END{exit(found?0:1)}\'',
            ]
        ).returncode
        == 0
    ):
        if MOUNT_SIZE != "":
            print("--mount_size needs a fresh emulator start (quit emu and re-run).")
            sys.exit(1)
        print("Android device/emulator already available.")
    else:
        print("Starting emulator: %s" % AVD_NAME)
        emu_extra = []
        if MOUNT_SIZE != "":
            mksdcard_bin = os.path.join(os.environ["ANDROID_HOME"], "emulator", "mksdcard")
            if not os.access(mksdcard_bin, os.X_OK):
                mksdcard_bin = subprocess.run(
                    ["bash", "-c", "command -v mksdcard 2>/dev/null || true"],
                    text=True,
                    capture_output=True,
                ).stdout.strip()
            if mksdcard_bin == "" or not os.access(mksdcard_bin, os.X_OK):
                print("mksdcard not found (expected under ANDROID_HOME/emulator).")
                sys.exit(1)
            if not os.path.isfile(MOUNT_SDCARD_IMG):
                print(
                    "Creating mount SD image: %s (%s)"
                    % (MOUNT_SDCARD_IMG, MOUNT_SIZE_NORM)
                )
                subprocess.run(
                    [mksdcard_bin, MOUNT_SIZE_NORM, MOUNT_SDCARD_IMG], check=True
                )
            emu_extra = ["-sdcard", MOUNT_SDCARD_IMG]

        # nohup emulator ... >/tmp/${REACT_PROJ_NAME}_emulator.log 2>&1 &
        # Same flags as run.sh including optional emu_extra sdcard
        # Then wait with the same timeout/adb until loops

        subprocess.run(
            [
                "bash",
                "-c",
                'nohup emulator -avd "$1" -no-snapshot -gpu "$2" -no-boot-anim "${@:3}" >/tmp/${REACT_PROJ_NAME}_emulator.log 2>&1 &',
                "bash",
                AVD_NAME,
                EMU_GPU if EMU_GPU != "" else "swiftshader_indirect",
            ]
            + emu_extra,
            check=True,
        )

        print("Waiting for emulator to appear in adb...")
        subprocess.run(
            [
                "bash",
                "-c",
                'timeout 240 bash -c \'until adb devices | awk "NR>1 && \\$2==\\"device\\"{ok=1} END{exit(ok?0:1)}"; do sleep 3; done\'',
            ],
            check=True,
        )
        print("Waiting for emulator boot completed...")
        subprocess.run(
            [
                "bash",
                "-c",
                "timeout 300 bash -c "
                "'until [[ \"$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d \"\\r\")\" == \"1\" ]]; do sleep 3; done'",
            ],
            check=True,
        )

    if MOUNT_HOST_PATH != "":
        print(
            "Pushing host path into emulator: %s -> /mnt/host" % MOUNT_HOST_PATH
        )
        subprocess.run(["adb", "wait-for-device"], check=True)
        subprocess.run(
            ["bash", "-c", "adb root >/dev/null"], check=True
        )
        subprocess.run(["adb", "wait-for-device"], check=True)
        subprocess.run(["adb", "shell", "mkdir", "-p", "/mnt/host"], check=True)
        if MOUNT_SIZE != "":
            subprocess.run(
                ["adb", "shell", "mount", "-o", "bind", "/sdcard", "/mnt/host"],
                check=True,
            )
        subprocess.run(
            ["adb", "push", "%s/." % MOUNT_HOST_PATH, "/mnt/host/"], check=True
        )


# input:
# output:
#   str: first non-emulator adb device id, or empty
def get_usb_device_id():
    return subprocess.check_output(
        [
            "bash",
            "-c",
            "adb devices | awk 'NR>1 && $2==\"device\" && $1 !~ /^emulator-/{print $1; exit}'",
        ],
        text=True,
    ).strip()


# input:
# output:
def ensure_metro():
    if (
        subprocess.run(
            [
                "bash",
                "-c",
                "curl -sf http://127.0.0.1:8081/status 2>/dev/null | grep -q 'packager-status:running'",
            ]
        ).returncode
        == 0
    ):
        print("Metro already running on 8081.")
        return
    print("Starting Metro in background...")

    # nohup npm start -- --port 8081 >/tmp/${REACT_PROJ_NAME}_metro.log 2>&1 &
    # Then the same timeout 90 until curl|grep packager-status loop
    # Fails the script if timeout exits non-zero

    subprocess.run(
        [
            "bash",
            "-c",
            "nohup npm start -- --port 8081 >/tmp/${REACT_PROJ_NAME}_metro.log 2>&1 &",
        ],
        check=True,
    )
    subprocess.run(
        [
            "bash",
            "-c",
            "timeout 90 bash -c "
            "'until curl -sf http://127.0.0.1:8081/status 2>/dev/null | grep -q \"packager-status:running\"; do sleep 1; done'",
        ],
        check=True,
    )


# input:
# output:
def run_android():
    if is_apple_host():
        print(
            "Apple/macOS detected: Android launch skipped (use Linux/Android host, or pass ios)."
        )
        return

    ensure_android_env()

    subprocess.run([sys.executable, os.path.join(ROOT, "build.py")], check=True)

    print("Build succeeded. Launching app with npm...")

    # Subshell-equivalent under ROOT: pick launch_target then npm run android
    # Same EMU_REQUESTED / get_usb_device_id case logic as run.sh
    # Locals: usb_device_id, launch_target

    usb_device_id = ""
    launch_target = ""
    if EMU_REQUESTED == 1:
        launch_target = "emu"
    else:
        try:
            usb_device_id = get_usb_device_id()
        except subprocess.CalledProcessError:
            usb_device_id = ""
        if usb_device_id == "":
            launch_target = "emu_fallback"
        else:
            launch_target = "usb"
    if launch_target == "emu":
        print(
            "Explicit --emu: launching emulator (-gpu %s)."
            % (EMU_GPU if EMU_GPU != "" else "swiftshader_indirect")
        )
        start_android_emulator_if_needed()
        ensure_metro()
        subprocess.run(
            ["npm", "run", "android", "--", "--no-packager"], cwd=ROOT, check=True
        )
    elif launch_target == "usb":
        print(
            "USB Android device detected: %s (launch target: physical device)"
            % usb_device_id
        )
        ensure_metro()
        subprocess.run(
            [
                "npm",
                "run",
                "android",
                "--",
                "--no-packager",
                "--deviceId",
                usb_device_id,
            ],
            cwd=ROOT,
            check=True,
        )
    elif launch_target == "emu_fallback":
        print("No USB Android device detected. Using emulator.")
        start_android_emulator_if_needed()
        ensure_metro()
        subprocess.run(
            ["npm", "run", "android", "--", "--no-packager"], cwd=ROOT, check=True
        )


# input:
# output:
#   bool: True when Darwin and xcodebuild is on PATH
def has_macos_ios_tooling():
    return (
        subprocess.run(
            [
                "bash",
                "-c",
                '[[ "$(uname -s)" == "Darwin" ]] && command -v xcodebuild >/dev/null 2>&1',
            ]
        ).returncode
        == 0
    )


# input:
# output:
#   str: first USB iOS device UDID, or empty
def get_ios_usb_device_udid():
    return subprocess.check_output(
        [
            "bash",
            "-c",
            "xcrun xctrace list devices 2>/dev/null "
            '| rg -v "Simulator|unavailable|MacBook|Mac mini|Mac Pro|Mac Studio|iMac|Apple Watch|Apple TV" '
            '| rg -i "iPhone|iPad" '
            '| rg -o "[0-9A-F-]{36}" '
            "| head -n 1",
        ],
        text=True,
    ).strip()


# input:
# output:
def start_ios_simulator_if_needed():
    booted_udid = subprocess.run(
        [
            "bash",
            "-c",
            'xcrun simctl list devices | rg "Booted" | rg -o "[0-9A-F-]{36}" | head -n 1 || true',
        ],
        text=True,
        capture_output=True,
    ).stdout.strip()
    if booted_udid != "":
        print("iOS simulator already booted: %s" % booted_udid)
        return

    sim_udid = subprocess.run(
        [
            "bash",
            "-c",
            'xcrun simctl list devices available | rg "iPhone" | rg -o "[0-9A-F-]{36}" | head -n 1 || true',
        ],
        text=True,
        capture_output=True,
    ).stdout.strip()
    if sim_udid == "":
        print("No available iOS simulator device found.")
        sys.exit(1)

    print("Booting iOS simulator: %s" % sim_udid)

    # Boot the chosen simulator and open Simulator.app
    # Same as run.sh: simctl boot || true; open -a Simulator || true
    # Errors from boot/open are ignored

    subprocess.run(
        ["bash", "-c", 'xcrun simctl boot "$1" >/dev/null 2>&1 || true', "bash", sim_udid]
    )
    subprocess.run(
        ["bash", "-c", "open -a Simulator >/dev/null 2>&1 || true"]
    )


# input:
# output:
def run_ios():
    if not has_macos_ios_tooling():
        print("iOS simulator/device launch requires macOS + Xcode. Skipping iOS.")
        return

    if (
        subprocess.run(
            ["bash", "-c", "command -v xcodebuild >/dev/null 2>&1"]
        ).returncode
        != 0
    ):
        print("xcodebuild not found. iOS launch requires macOS + Xcode.")
        sys.exit(1)

    subprocess.run(
        [sys.executable, os.path.join(ROOT, "build.py"), "ios"], check=True
    )

    try:
        ios_udid = get_ios_usb_device_udid()
    except subprocess.CalledProcessError:
        ios_udid = ""

    # Launch under ROOT: USB device when ios_udid set, else simulator
    # Same branch as run.sh subshell
    # npm run ios with optional --udid

    if ios_udid != "":
        print(
            "USB iOS device detected: %s (launch target: physical device)" % ios_udid
        )
        subprocess.run(
            ["npm", "run", "ios", "--", "--udid", ios_udid], cwd=ROOT, check=True
        )
    else:
        print("No USB iOS device detected. Using iOS simulator.")
        start_ios_simulator_if_needed()
        subprocess.run(["npm", "run", "ios"], cwd=ROOT, check=True)


# input:
# output:
def run_auto():
    if is_apple_host():
        print("Auto mode (Apple/macOS): iOS only; Android skipped.")
        run_ios()
        return
    print("Auto mode: prefer physical USB devices; fallback to simulators.")
    run_android()
    run_ios()


if PLATFORM == "android":
    run_android()
elif PLATFORM == "ios":
    if EMU_REQUESTED == 1:
        print("--emu is Android-only.")
        sys.exit(1)
    run_ios()
elif PLATFORM == "auto":
    run_auto()
else:
    print(
        "Usage: %s [auto|android|ios] [--emu|--emu=<gpu>] [--mount=<host_path>] [--mount_size=<size>]"
        % sys.argv[0]
    )
    sys.exit(1)
