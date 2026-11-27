# app_dev_harness

Bare React Native (Option B) boilerplate helloworld basic function. => Launch app and show HelloWorld. 

## Step-by-step

You type `./setup.py` to install toolchain and ./build.py to build the project and then `./run.sh android|ios`.
See below for details on usage: 
<table>
<tr>
<th align="center">Step</th>
<th align="center">Android (Linux)</th>
<th align="center">iOS (macOS + Xcode)</th>
</tr>
<tr>
<td align="center">Setup</td>
<td align="center"><code>cd /path/to/lumina_mm_conv</code> (enter repo)</td>
<td align="center"><code>cd /path/to/lumina_mm_conv</code> (enter repo)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"><code>./setup.sh</code> (install Node/JDK/Ruby, Android SDK + emulator, create AVD <code>lumina_api30</code>, <code>npm install</code>, write <code>.setup.env</code>)</td>
<td align="center"><code>./setup.sh</code> (install Node/JDK/Ruby, Homebrew/CocoaPods, check Xcode, <code>npm install</code>, write <code>.setup.env</code>)</td>
</tr>
<tr>
<td align="center">Build</td>
<td align="center"><code>./build.sh android</code> (run Android build job only)</td>
<td align="center"><code>./build.sh ios</code> (run iOS build job only)</td>
</tr>
<tr>
<td align="center">Launch on device</td>
<td align="center"><code>adb devices</code> (list connected devices)</td>
<td align="center"><code>xcrun xctrace list devices</code> (basic status)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"><code>npm run android -- --no-packager --deviceId &lt;id&gt;</code> (install and launch on USB device)</td>
<td align="center"><code>xcrun devicectl list devices --json-output /tmp/d.json</code> (write CoreDevice JSON)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"></td>
<td align="center"><code>jq -r '…' /tmp/d.json</code> (advanced status: name, udid, <code>tunnelState</code>, <code>transportType</code>; USB =&gt; <code>wired</code>, network =&gt; <code>localNetwork</code>; full filter below)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"></td>
<td align="center"><code>npm run ios -- --udid &lt;udid&gt;</code> (install and launch on USB device; same on MacBook)</td>
</tr>
<tr>
<td align="center">Launch on emulator</td>
<td align="center"><code>emulator -avd lumina_api30 ...</code> (start AVD and wait for boot)</td>
<td align="center"><code>xcrun simctl boot &lt;udid&gt;</code> (boot iPhone Simulator)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"><code>npm run android -- --no-packager</code> (install and launch on emulator)</td>
<td align="center"><code>open -a Simulator</code> (open Simulator app)</td>
</tr>
<tr>
<td align="center"></td>
<td align="center"></td>
<td align="center"><code>npm run ios</code> (install and launch on simulator)</td>
</tr>
</table>

Bare `./build.sh` (no args) runs lint, typecheck, test, **android and ios** (both platforms). Use `./build.sh android` or `./build.sh ios` for one platform only.

What those commands do:

1. **Setup** (`cd` / `./setup.sh`) — enter repo; install Node/JDK/Ruby tooling; Android SDK + emulator and AVD `lumina_api30` on Linux; on macOS also Homebrew/CocoaPods/Xcode checks; `npm install`; write `.setup.env`.
2. **Build** (`./build.sh android` / `./build.sh ios`) — platform-specific jobs. Bare `./build.sh` applies to **both** (full suite: lint, typecheck, test, android, ios; android skipped on macOS; ios skipped without Xcode). Loads `.setup.env` when present.
3. **Launch on device** — Android: `adb devices` then `npm run android -- --no-packager --deviceId <id>`. iOS: `xcrun xctrace list devices` (basic status); then `xcrun devicectl list devices --json-output /tmp/d.json` and `jq -r '.result.devices[] | "\(.deviceProperties.name)\tudid=\(.hardwareProperties.udid)\t\(.connectionProperties.tunnelState)\t\(.connectionProperties.transportType)"' /tmp/d.json` (advanced status: USB => `wired`, network/wireless => `localNetwork`); then `npm run ios -- --udid <udid>`.
4. **Launch on emulator** — Android: `emulator -avd lumina_api30 ...` then `npm run android -- --no-packager`. iOS: `xcrun simctl boot <udid>`, `open -a Simulator`, then `npm run ios`.

| | `./setup.sh` | `./run.sh` | `./build.sh` | `./buildwrapper.sh` |
|---|---|---|---|---|
| Setup | yes | no | no | yes |
| Build | no | yes | yes | yes |
| Emulator / device | no | yes | no | no |
| Launch | no | yes | no | yes |
| Log file | no | no | no | yes |
| Step-by-step path? | yes | yes | yes | no |

## Sideloading persistence info

For why Debug sideloads break after Metro stop/disconnect and how to leave a lasting install on device, see [README_ADVANCED.md](./README_ADVANCED.md).

## Developer guide / info

For project structure, modules, and local development notes, see [developer.md](./developer.md).

## Glossary term

For shared terminology used in this project, see [Glossary / Terms](./developer.md#glossary--terms).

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


