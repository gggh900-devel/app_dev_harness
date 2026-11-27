# Android emulator launch options

AVD `config.ini` is created by `avdmanager` during `setup.sh`. `run.sh` also passes `-gpu` on the emulator CLI.

| hw.gpu.mode | hw.gpu.enabled (appropriate) | Meaning | command |
|---|---|---|---|
| `auto` | `yes` | Pick renderer automatically (default) | `emulator -avd lumina_api30 -no-snapshot -gpu auto -no-boot-anim` |
| `host` | `yes` | Host GPU drivers | `emulator -avd lumina_api30 -no-snapshot -gpu host -no-boot-anim` |
| `software` | `yes` | Default software renderer | `emulator -avd lumina_api30 -no-snapshot -gpu software -no-boot-anim` |
| `lavapipe` | `yes` | Lavapipe software Vulkan; software GLES | `emulator -avd lumina_api30 -no-snapshot -gpu lavapipe -no-boot-anim` |
| `swiftshader` | `yes` | SwiftShader for GLES + Vulkan | `emulator -avd lumina_api30 -no-snapshot -gpu swiftshader_indirect -no-boot-anim` |
| `swangle` | `yes` | ANGLE+SwiftShader GLES; SwiftShader Vulkan | `emulator -avd lumina_api30 -no-snapshot -gpu swangle -no-boot-anim` |
