# setup.sh

Idempotent host bootstrap for app_dev_harness.

## What it does

- Matches the host OS to `config_versions.json` (`c9s` / `c10s` / `darwin`).
- Installs OS packages (Node, JDK, Ruby, build tools, etc.).
- Installs Android cmdline-tools, SDK packages, platform-tools (zip mode), and creates AVD `helloworld_app_dev`.
- Runs `npm install` and ensures native modules (`ffmpeg-kit-react-native`, `react-native-fs`, `react-native-image-picker`).
- Applies dependency patches (Foojay resolver, SQLite, FFmpeg Kit AAR).
- Writes `.setup.env` and `.setup.stamp`.

## Idempotency

- Skips installs when `.setup.stamp` matches the current lockfile/OS key **and** `node_modules/.bin` entries are real symlinks.
- If `.bin` contains copied (non-symlink) files — which breaks `patch-package` — setup removes `.bin` (or wipes `node_modules`) and reinstalls until links are healthy.
- Re-running `./setup.sh` is safe; use `FORCE_SETUP=1` to force a full reinstall path.

## Usage

```sh
./setup.sh          # default: ADB via SDK zip (platform-tools)
./setup.sh --zip    # same
./setup.sh --rpm    # Linux only: expect adb from RPM/dnf
```

Next: `source .setup.env`, then `./run.sh android` or `./buildwrapper.sh`.
