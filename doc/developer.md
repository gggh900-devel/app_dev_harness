# Developer Guide — app_dev_harness

## 1. Project Introduction

The app lets a user:

- **Browse / pick media** from the device using the system document picker
  (`@react-native-documents/picker`).
- **Choose a conversion format** from a dropdown (`@react-native-picker/picker`)
  of `audio-*` and `video-*` targets: `audio-mp3`, `audio-aac`, `audio-wav`,
  `video-mp4`, `video-mov`.
- **Convert** the selected media, with a foreground queue and a
  **background convert** flow (currently an initial placeholder pipeline).

A distinctive part of the codebase is the **AV identification** subsystem under
`src/av-modules/`. It performs song identification through a *daisy-chain
resolver*: a primary local-fingerprint DB lookup, and if confidence falls below
`0.9`, a fallback "singer-fusion" module (ECAPA-TDNNLite–class embeddings fused
with fingerprint hints). Results (artist, song, confidence, whether AI was used)
are attached to each queued media item.

Concurrency is platform-aware: up to **4** simultaneous conversions on Android,
**2** on iOS (`MAX_SYSTEM_CONCURRENCY`).

Persistence uses `react-native-sqlite-storage`, and layout safety is handled by
`react-native-safe-area-context`.

Target runtime: **Node >= 22.11**, React 19.2, React Native 0.85.2.

---

## 2. Platform Choice & Justification

### Chosen platform: React Native (Android + iOS from one TypeScript codebase)

The project targets **both Android and iOS** from a single React
Native/TypeScript codebase. This is the right fit here because the app is a
UI-centric media tool that must ship to both mobile stores with a small team,
while still needing **native module access** (document picker, SQLite,
background work, and future native conversion codecs).

**Why both Android and iOS matter for this app**

- **Android** provides the widest device reach, permissive file-system / SAF
  access for media browsing, higher allowed conversion concurrency (4), and the
  simplest local dev loop on Linux (emulator + `adb`, no Apple hardware needed).
- **iOS** reaches the high-engagement segment, offers a tightly controlled media
  stack and predictable hardware, and is required for App Store distribution and
  TestFlight beta testing.

React Native shares the entire JS/TS UI and business logic (the picker flow, the
conversion queue, and the whole `av-modules` daisy-chain resolver) across both,
while still allowing per-platform native code in `android/` and `ios/`.

### Advantages vs. up to 3 alternative choices

**vs. Native (Kotlin/Swift, two separate codebases)**
- One TypeScript codebase instead of two; the resolver/queue logic is written
  once, not duplicated in Kotlin and Swift.
- Faster iteration via Metro **Fast Refresh**; no full native rebuild per UI
  change.
- Still keeps native escape hatches (`android/`, `ios/`) when a codec or
  background service genuinely needs native code — so we don't lose native power.
- Trade-off accepted: raw native gives marginally better peak performance and
  first-day access to brand-new OS APIs, which this app doesn't require.

**vs. Flutter (Dart)**
- Reuses the existing **JS/TS + npm** ecosystem and team skills; no new language
  (Dart) or separate toolchain to adopt.
- Direct access to the mature npm module set already used here
  (`react-native-sqlite-storage`, document picker) without needing equivalent
  Flutter plugins.
- Uses real platform-native UI components rather than a self-drawn (Skia) canvas,
  giving more natural platform look-and-feel for pickers and dialogs.

**vs. Expo (managed workflow)**
- The **bare** workflow keeps full control of the native `android/`/`ios/`
  projects, Gradle config, Podfile, and signing — needed for custom native
  conversion/codec modules and background execution.
- No dependency on Expo's managed native module allow-list or EAS build service;
  builds run through standard Gradle / Xcode and plain GitHub Actions.

**vs. PWA / hybrid web (Cordova/Capacitor)**
- Real native performance and threading for CPU-heavy media conversion, instead
  of a WebView.
- First-class native file access, background tasks, and store distribution
  (Play Store / App Store, TestFlight) that a PWA cannot fully match.

---

## 3. Tooling Overview (npm, Android `adb`, iOS `bundle`)

### npm — JavaScript/TypeScript toolchain
`npm` manages dependencies and drives the React Native workflow. Scripts from
`package.json`:

- `npm start` — start the **Metro** bundler (JS bundling + Fast Refresh).
- `npm run android` — build & launch on an Android emulator/device
  (`react-native run-android`).
- `npm run ios` — build & launch on an iOS simulator/device (macOS only).
- `npm run lint` — ESLint (`@react-native/eslint-config`).
- `npm test` — Jest (`@react-native/jest-preset`).
- `npm ci` — clean, lockfile-exact install used in CI.

Type-checking is `npx tsc --noEmit`. Node **>= 22.11** is required.

### Android `adb` — device/emulator bridge
`adb` (Android Debug Bridge, from the Android SDK platform-tools) is how the
project talks to Android targets:

- **Device/emulator detection**: `run.sh` calls `adb devices` to decide between a
  connected **USB physical device** (preferred) and booting the emulator AVD
  (`helloworld_app_dev`); a detected USB device is passed via
  `npm run android -- --deviceId <id>`.
- **App install**: debug/release APKs are installed with `adb install`
  (see `README.md`).
- **Environment**: `setup.sh` provisions the SDK, `platform-tools`, and the
  emulator, then puts `adb`/`emulator` on `PATH` via `.setup.env`.

### iOS `bundle` — Ruby Bundler for CocoaPods (macOS only)
`bundle` is **Ruby Bundler**, used to pin and run the iOS native dependency
tooling (CocoaPods) from the repo `Gemfile`:

- `bundle install` — install the pinned Ruby gems (CocoaPods, etc.).
- `bundle exec pod install` — install the iOS native pods into the Xcode
  workspace (`ios/app_dev_harness.xcworkspace`).
- Then `npm run ios` builds/launches. iOS build/launch requires **macOS +
  Xcode** and is skipped automatically on Linux (`build.sh` / `run.sh` guard on
  `xcodebuild`).

> Note: two different "bundle" concepts exist — Ruby's `bundle` (above, for
> pods) and the JS "bundle" produced by Metro. In this repo, `bundle`/`Gemfile`
> refers to the Ruby/CocoaPods tooling.

### Orchestration scripts
- `setup.sh` — one-time environment provisioning (Node, JDK 17, Android SDK/AVD;
  on macOS: Homebrew, CocoaPods, Xcode check). Writes `.setup.env`.
- `build.sh [all|lint|typecheck|test|android|ios]` — CI-style build; stages
  artifacts into `build/bin/android` and `build/bin/ios`.
- `buildwrapper.sh` — runs `setup.sh` → sources `.setup.env` → `build.sh`, logs
  to `log/`, then launches Android.
- `run.sh [auto|android|ios]` — build then launch, preferring USB devices and
  falling back to emulator/simulator.
- CI: `.github/workflows/mobile-build.yml` — `android` job on `ubuntu-latest`
  (debug APK), `ios` job on `macos-latest` (pods + simulator build), both
  uploading artifacts.

---

## 4. Folder Structure (top level + 2nd level)

### Top level
```
.
├── App.tsx                 # Root React component: picker, format dropdown, convert queue
├── index.js                # AppRegistry entry (registers App under app.json name)
├── app.json                # App name / displayName (app_dev_harness / app_dev_harness)
├── package.json            # Dependencies + npm scripts
├── package-lock.json       # Locked dependency graph (used by npm ci)
├── tsconfig.json           # TypeScript config
├── babel.config.js         # Babel (React Native preset)
├── metro.config.js         # Metro bundler config
├── jest.config.js          # Jest config
├── .eslintrc.js            # ESLint config
├── .prettierrc.js          # Prettier config
├── Gemfile                 # Ruby gems (CocoaPods) for iOS
├── setup.sh                # Environment provisioning
├── build.sh                # Build/lint/typecheck/test + artifact staging
├── buildwrapper.sh         # setup -> env -> build -> launch, with logging
├── run.sh                  # Build then launch (USB-first, emulator fallback)
├── README.md               # User-facing run/upload instructions
├── src/                    # App logic (TypeScript)
├── android/                # Native Android (Gradle) project
├── ios/                    # Native iOS (Xcode) project
├── __tests__/              # Jest tests
├── node_modules/           # Installed npm packages (generated)
└── .github/                # CI workflows
```

### Second level (key directories)

**`src/`** — application logic
```
src/
└── av-modules/
    ├── types.ts                       # SongMetadataQuery, SongIdentification, AvIdentificationModule
    ├── daisy-chain-resolver.ts        # Primary DB -> AI fallback resolution (confidence >= 0.9)
    ├── fingerprint-local-db/          # Primary identifier (local fingerprint DB)
    │   ├── db.ts
    │   └── module.ts
    └── fingerprint-singer-fusion/     # AI fallback (singer-fusion embeddings)
        └── module.ts
```

**`android/`** — native Android (Gradle)
```
android/
├── app/                    # App module: build.gradle, proguard-rules.pro, debug.keystore, src/
├── build.gradle            # Root Gradle config
├── settings.gradle         # Gradle module settings
├── gradle.properties       # Gradle/RN properties
├── gradle/wrapper/         # Gradle wrapper distribution
├── gradlew / gradlew.bat   # Gradle wrapper launchers
```

**`ios/`** — native iOS (Xcode)
```
ios/
├── app_dev_harness/                 # App sources & resources
│   ├── AppDelegate.swift
│   ├── Info.plist
│   ├── PrivacyInfo.xcprivacy
│   ├── LaunchScreen.storyboard
│   └── Images.xcassets
├── app_dev_harness.xcodeproj/       # Xcode project (project.pbxproj)
├── Podfile                          # CocoaPods native dependencies
└── .xcode.env                       # Xcode build environment
```

**`.github/`** — CI
```
.github/
└── workflows/
    └── mobile-build.yml    # android (ubuntu) + ios (macos) build & artifact upload
```

**`__tests__/`** — Jest test suite for the app.

---

## Glossary / Terms

| Term | Description | Platform |
|------|-------------|----------|
| `@react-native-documents/picker` | React Native library for picking files via the system document UI. | both |
| `@react-native-picker/picker` | React Native picker component used to choose conversion target formats. | both |
| `adb` (Android Debug Bridge) | Android SDK tool to detect devices or emulators, install APKs, and drive `run-android`. | Android |
| APK | Android application package; the installable debug or release build artifact. | Android |
| App Registry | React Native entry that registers the root component under the `app.json` name. | both |
| App Store | Apple’s iOS distribution store for shipping and discovering apps. | iOS |
| AVD | Android Virtual Device; local emulator image (e.g. `helloworld_app_dev`) when no USB device is present. | Android |
| Babel | JavaScript transpiler; this project uses the React Native Babel preset via `babel.config.js`. | both |
| Bare React Native | Non-Expo workflow with full ownership of native `android/` and `ios/` projects. | both |
| CocoaPods | iOS native dependency manager; installs pods from the `Podfile` into the Xcode workspace. | iOS |
| Daisy-chain resolver | AV identification pipeline: local fingerprint DB first, then AI singer-fusion if confidence is below 0.9. | both |
| Document picker | System UI (via `@react-native-documents/picker`) for browsing and selecting media files. | both |
| EAS | Expo Application Services; managed Expo cloud builds, avoided here by using bare React Native. | both |
| ECAPA-TDNNLite | Compact speaker-embedding model class used by the singer-fusion fallback identifier. | both |
| ESLint | Linter for JavaScript and TypeScript; run via `npm run lint` with `@react-native/eslint-config`. | both |
| Expo | Managed React Native platform; contrasted with this app’s bare workflow. | both |
| Fast Refresh | Metro feature that updates JavaScript or TypeScript UI changes without a full native rebuild. | both |
| Flutter | Alternative cross-platform UI framework (Dart) considered instead of React Native. | both |
| Gemfile | Ruby Bundler manifest pinning CocoaPods and related iOS gems. | iOS |
| Gradle | Android build system that configures and builds the `android/` project. | Android |
| Gradle wrapper (`gradlew`) | Checked-in launcher that runs a pinned Gradle version without a global install. | Android |
| Homebrew | macOS package manager used by `setup.sh` when provisioning the iOS toolchain. | iOS |
| Info.plist | iOS app property list for bundle metadata, permissions, and runtime settings. | iOS |
| Jest | JavaScript test runner; `npm test` uses `@react-native/jest-preset`. | both |
| JDK 17 | Java Development Kit version required to build the Android Gradle project. | Android |
| Kotlin | Android’s preferred native language; alternative to a shared React Native TypeScript codebase. | Android |
| `MAX_SYSTEM_CONCURRENCY` | Cap on parallel conversions: 4 on Android, 2 on iOS. | both |
| Metro | React Native JavaScript bundler started by `npm start`; serves the app and Fast Refresh. | both |
| npm | Node package manager for dependencies and scripts (`start`, `android`, `ios`, `ci`, and others). | both |
| Node | JavaScript runtime; this project requires Node 22.11 or newer for the React Native toolchain. | both |
| Play Store | Google’s Android app distribution store. | Android |
| Podfile | CocoaPods manifest listing native iOS dependencies for the `ios/` project. | iOS |
| Prettier | Code formatter configured via `.prettierrc.js`. | both |
| ProGuard | Android shrinker and obfuscator rules under `android/app/proguard-rules.pro`. | Android |
| React Native | Cross-platform framework for Android and iOS UIs from one TypeScript codebase. | both |
| `react-native-safe-area-context` | Library that pads UI for notches and system safe areas. | both |
| `react-native-sqlite-storage` | SQLite persistence library used for on-device storage. | both |
| Ruby Bundler (`bundle`) | Pins and runs CocoaPods via `bundle install` and `bundle exec pod install`. | iOS |
| SAF | Android Storage Access Framework; permissive media file access on device. | Android |
| Singer-fusion | AI fallback AV module that fuses speaker embeddings with fingerprint hints. | both |
| Skia | Flutter’s self-drawn canvas rendering approach, contrasted with native React Native UI. | both |
| Swift | Apple’s native language for iOS; used in `AppDelegate.swift` and as a React Native alternative. | iOS |
| SwiftShader | CPU software GLES/Vulkan renderer used by the Android emulator when host GPU is not used (e.g. `-gpu swiftshader_indirect` in `run.sh`). | Android |
| TestFlight | Apple’s beta distribution channel for pre-App Store iOS builds. | iOS |
| TypeScript | Typed JavaScript used for the shared app UI and `src/` business logic. | both |
| WebView / Capacitor / Cordova | Hybrid web shells; rejected in favor of native React Native performance and file access. | both |
| Xcode | Apple IDE and toolchain required to build and run the iOS app (macOS only). | iOS |
| `xcworkspace` | Xcode workspace produced after `pod install`; includes the app and CocoaPods. | iOS |
