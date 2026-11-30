#!/usr/bin/env python3

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_ANDROID = os.path.join(ROOT, "build", "bin", "android")
OUT_IOS = os.path.join(ROOT, "build", "bin", "ios")


# input:
# output:
#   bool: True when uname -s is Darwin
def is_apple_host():
    return subprocess.check_output(["uname", "-s"], text=True).strip() == "Darwin"


os.makedirs(OUT_ANDROID, exist_ok=True)
os.makedirs(OUT_IOS, exist_ok=True)

if os.path.isfile(os.path.join(ROOT, ".setup.env")):

    # Source .setup.env into this process the same way bash source does
    # Runs a bash snippet that prints KEY=VALUE after sourcing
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


# input:
# output:
def patch_sqlite_gradle_jcenter():

    # For each sqlite android build.gradle path: skip if missing
    # If grep finds jcenter(), print patch message and perl-replace to mavenCentral()
    # Same loop body as build.sh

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
        if subprocess.run(["grep", "-Eq", r"jcenter\(\)", f]).returncode == 0:
            print(
                f"[build] Patching {os.path.basename(os.path.dirname(f))}/build.gradle jcenter() -> mavenCentral()."
            )
            subprocess.run(
                ["perl", "-0pi", "-e", r"s/jcenter\(\)/mavenCentral()/g", f],
                check=True,
            )


# input:
# output:
def patch_sqlite_rn_config():
    cfg = os.path.join(
        ROOT, "node_modules", "react-native-sqlite-storage", "react-native.config.js"
    )
    if not os.path.isfile(cfg):
        return
    if (
        subprocess.run(
            ["grep", "-Eq", r"project: '\./platforms/ios/SQLite\.xcodeproj'", cfg]
        ).returncode
        != 0
    ):
        return
    print(
        "[build] Patching react-native-sqlite-storage react-native.config.js ios.project -> ios: {}."
    )

    # perl in-place replace of ios project block with ios: {}
    # Same substitution string as build.sh
    # Runs only when the grep guard above matched

    subprocess.run(
        [
            "perl",
            "-0pi",
            "-e",
            r"s/ios:\s*\{\s*project:\s*'\.\/platforms\/ios\/SQLite\.xcodeproj'\s*\}/ios: {}/s",
            cfg,
        ],
        check=True,
    )


patch_sqlite_gradle_jcenter()
patch_sqlite_rn_config()


# input:
# output:
def job_lint():
    subprocess.run(["npm", "run", "lint"], check=True)


# input:
# output:
def job_typecheck():
    subprocess.run(["npx", "tsc", "--noEmit"], check=True)


# input:
# output:
def job_test():
    subprocess.run(["npm", "test", "--", "--ci"], check=True)


# input:
# output:
def job_android():
    if is_apple_host():
        print("Apple/macOS detected: Android build skipped.")
        return

    os.environ["ANDROID_HOME"] = os.environ.get(
        "ANDROID_HOME", os.path.join(os.environ["HOME"], "Android", "Sdk")
    )
    os.environ["ANDROID_SDK_ROOT"] = os.environ.get(
        "ANDROID_SDK_ROOT", os.environ["ANDROID_HOME"]
    )
    if not os.path.isdir(os.environ["ANDROID_HOME"]):
        print(f"[build] ANDROID_HOME missing: {os.environ['ANDROID_HOME']}")
        sys.exit(1)
    with open(os.path.join(ROOT, "android", "local.properties"), "w", encoding="utf-8") as fh:
        fh.write("sdk.dir=%s\n" % os.environ["ANDROID_HOME"])
    if os.environ.get("JAVA_HOME"):
        os.environ["PATH"] = (
            os.path.join(os.environ["JAVA_HOME"], "bin") + os.pathsep + os.environ["PATH"]
        )
    os.environ["PATH"] = (
        os.path.join(os.environ["ANDROID_HOME"], "platform-tools")
        + os.pathsep
        + os.path.join(os.environ["ANDROID_HOME"], "emulator")
        + os.pathsep
        + os.path.join(os.environ["ANDROID_HOME"], "cmdline-tools", "latest", "bin")
        + os.pathsep
        + os.environ["PATH"]
    )

    # cd android and run gradlew clean assembleDebug assembleRelease
    # Same as bash subshell in job_android
    # Fails if gradle exits non-zero

    subprocess.run(
        ["./gradlew", "clean", "assembleDebug", "assembleRelease"],
        cwd=os.path.join(ROOT, "android"),
        check=True,
    )

    # Stage artifacts with cp -f ... || true (ignore missing)
    # debug apk, release apk, and release *.aab into OUT_ANDROID
    # Exact same shell cp commands as build.sh

    subprocess.run(
        [
            "bash",
            "-c",
            'cp -f "$1" "$2/" || true',
            "bash",
            os.path.join(
                ROOT, "android", "app", "build", "outputs", "apk", "debug", "app-debug.apk"
            ),
            OUT_ANDROID,
        ]
    )
    subprocess.run(
        [
            "bash",
            "-c",
            'cp -f "$1" "$2/" || true',
            "bash",
            os.path.join(
                ROOT,
                "android",
                "app",
                "build",
                "outputs",
                "apk",
                "release",
                "app-release.apk",
            ),
            OUT_ANDROID,
        ]
    )
    subprocess.run(
        [
            "bash",
            "-c",
            'cp -f "$1"/*.aab "$2/" || true',
            "bash",
            os.path.join(
                ROOT, "android", "app", "build", "outputs", "bundle", "release"
            ),
            OUT_ANDROID,
        ]
    )


# input:
# output:
def job_ios():
    if (
        subprocess.run(
            ["bash", "-c", "command -v xcodebuild >/dev/null 2>&1"]
        ).returncode
        != 0
    ):
        print("xcodebuild not found (iOS build requires macOS + Xcode). Skipping iOS build.")
        return

    # bundle install and pod install inside ios/
    # Same as bash subshell cd "$ROOT/ios"
    # Then xcodebuild Release iphonesimulator build

    subprocess.run(["bundle", "install"], cwd=os.path.join(ROOT, "ios"), check=True)
    subprocess.run(
        ["bundle", "exec", "pod", "install"], cwd=os.path.join(ROOT, "ios"), check=True
    )
    subprocess.run(
        [
            "xcodebuild",
            "-workspace",
            os.path.join(ROOT, "ios", os.environ["REACT_PROJ_NAME"] + ".xcworkspace"),
            "-scheme",
            os.environ["REACT_PROJ_NAME"],
            "-configuration",
            "Release",
            "-sdk",
            "iphonesimulator",
            "-derivedDataPath",
            os.path.join(ROOT, "build", "derived-ios"),
            "build",
        ],
        check=True,
    )

    # Resolve APP_PATH via the same embedded python walk as build.sh
    # Then cp -R into OUT_IOS when the .app directory exists
    # cwd for the finder is ROOT so build/derived-ios matches

    APP_PATH = subprocess.check_output(
        [
            "python",
            "-c",
            'import os\n'
            'root = os.path.abspath("build/derived-ios")\n'
            'found = ""\n'
            "for base, dirs, files in os.walk(root):\n"
            "    for d in dirs:\n"
            '        if d.endswith(".app"):\n'
            "            found = os.path.join(base, d)\n"
            "            break\n"
            "    if found:\n"
            "        break\n"
            "print(found)\n",
        ],
        cwd=ROOT,
        text=True,
    ).strip()

    if APP_PATH != "" and os.path.isdir(APP_PATH):
        subprocess.run(["cp", "-R", APP_PATH, OUT_IOS + "/"], check=True)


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

if (sys.argv[1] if len(sys.argv) > 1 else "all") == "lint":
    job_lint()
elif (sys.argv[1] if len(sys.argv) > 1 else "all") == "typecheck":
    job_typecheck()
elif (sys.argv[1] if len(sys.argv) > 1 else "all") == "test":
    job_test()
elif (sys.argv[1] if len(sys.argv) > 1 else "all") == "android":
    job_android()
elif (sys.argv[1] if len(sys.argv) > 1 else "all") == "ios":
    job_ios()
elif (sys.argv[1] if len(sys.argv) > 1 else "all") == "all":
    job_lint()
    job_typecheck()
    job_test()
    job_android()
    job_ios()
else:
    print(f"Usage: {sys.argv[0]} [all|lint|typecheck|test|android|ios]")
    sys.exit(1)

print("Done. Artifacts staged in:")
print(f"  {OUT_ANDROID}")
print(f"  {OUT_IOS}")
