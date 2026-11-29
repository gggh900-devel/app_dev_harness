# Lumina MM Converter

Bare React Native (Option B) boilerplate for a media conversion app with:
- media browse button
- conversion format dropdown (`audio-*` and `video-*`)
- convert action
- background convert action (initial placeholder flow)

## Local Run

Fresh CentOS (or other Linux) host → Android emulator → app running:

```sh
cd /path/to/app_dev_harness
./setup.sh
./run.sh android
```

What those two commands do:

1. `./setup.sh` — installs Node/JDK/Ruby tooling, Android SDK + platform-tools + emulator, creates AVD `lumina_api30`, runs `npm install`, writes `.setup.env`.
2. `./run.sh android` — runs `./build.sh` (loads `.setup.env` automatically), starts AVD `lumina_api30` when no USB device is present, launches the app with `npm run android`.

iOS (macOS + Xcode only):

```sh
cd /path/to/app_dev_harness
./setup.sh
./run.sh ios
```

| | Local run (documented) | `./buildwrapper.sh` |
|---|---|---|
| Commands | `./setup.sh` then `./run.sh android` or `./run.sh ios` | `./buildwrapper.sh` alone |
| Setup | you run `./setup.sh` once | re-runs `./setup.sh` every time |
| Build | `./run.sh` → `./build.sh` | `./build.sh` |
| Emulator / device | yes (`run.sh`: USB or AVD / simulator) | no |
| Launch | `npm run android` / `npm run ios` via `run.sh` | `npm run android` / `npm run ios` directly |
| Log file | no | yes (`log/build.sh-*.log`) |
| Local run path? | yes | no |

## Quick Testing

Android on CentOS/Linux is feasible:
- Android emulator through Android Studio AVD
- physical Android device via USB and `adb`

Apple simulation on Linux is not feasible:
- iOS simulator and macOS app runtime require macOS + Xcode

## Device Upload Instructions

Android:
- debug/release install via `adb install`
- internal distribution using Play Console internal testing

iOS:
- direct install from Xcode to registered device
- TestFlight for team and user testing

## Production Upload Instructions

Android (Google Play):
- create signing keystore
- build signed AAB
- upload to Play Console
- promote from internal/closed testing to production

iOS (App Store):
- archive and sign on macOS with Xcode
- upload to App Store Connect via Xcode, Transporter, or Fastlane
- submit to TestFlight and App Review

## CI Workflows

Workflow file: `.github/workflows/mobile-build.yml`
- `android` job on `ubuntu-latest` builds debug APK
- `ios` job on `macos-latest` installs pods and builds simulator target
