# Always-Applied Kernel Patches (`patches/always/`)

Drop standard unified diff files (`*.patch`) into this directory to apply them
unconditionally on top of the upstream `sm8250` kernel tree before compilation.

## Conventions
- Name files with a zero-padded numeric prefix so order is deterministic:
  - `0001-fix-oneui9-example.patch`
  - `0002-adjust-psyche-sensor.patch`
- Always save patches with **LF** line endings (`.gitattributes` enforces this).
- During CI (`scripts/apply_patches.sh`), every `*.patch` in this directory is
  validated with `git apply --check` before `git apply` is executed; any hunk
  mismatch fails the build immediately.
- Use this folder during **Phase 2** when real `pstore`/`dmesg`/`logcat` logs
  from the `topaz` One UI 9 -> stock `psyche` port identify kernel-level fixes.
