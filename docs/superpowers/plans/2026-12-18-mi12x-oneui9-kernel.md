# Xiaomi 12X (`psyche`) One UI 9 Kernel Builder Repository — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a push-ready, modular GitHub Actions kernel builder repository at `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\` that compiles a MIUI/HyperOS-driver-preserving, One UI 9 (Android 17)-compatible Linux 4.19 kernel for Xiaomi 12X (`psyche`) and outputs both a Boot Header v3-safe AnyKernel3 ZIP and a Phase-2 raw boot-assets bundle.

**Architecture:** Lightweight builder repository (no kernel source committed) with pinned upstream coordinates in `config/upstream.env`, three composable Kconfig fragments merged via Python-backed tooling and verified by a hard-fail Kconfig checker, idempotent anchor-checked Python patchers for SELinux bring-up permissive mode and Android 17 `uname` spoofing, Boot Header v3-safe AnyKernel3 packaging (`boot` `Image` only), and a single `ubuntu-24.04` GitHub Actions workflow driven by `workflow_dispatch` (plus tag releases).

**Tech Stack:** Bash (POSIX/GNU on `ubuntu-24.04`), Python 3 (`unittest`, `PyYAML`, standard library — verified Python 3.15.2 + PyYAML locally on Windows; Python 3.12 on `ubuntu-24.04`), GitHub Actions YAML, Kconfig fragments, AnyKernel3 (`ak3-core.sh`).

**Spec:** [mi12x-oneui9-kernel-design.md](file:///C:/Users/Admin/.gemini/antigravity/brain/8fd900d1-5e46-4963-8bf4-815259734f1d/mi12x-oneui9-kernel-design.md)

---

## Global Constraints

- Target project directory: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\` (note: `git` is not installed on this Windows host, so tasks verify via `python -m unittest` instead of local `git commit`; `README.md` provides exact push instructions).
- Target device: `TARGET_DEVICE=psyche` (Xiaomi 12X, Qualcomm Snapdragon 870 / `sm8250`, Virtual A/B, `BOARD_BOOT_HEADER_VERSION := 3`, `boot` = kernel `Image`, `vendor_boot` = `dtb` + vendor/recovery ramdisk, separate `dtbo`).
- Pinned upstream kernel: `https://github.com/fuxue-linkong/kernel_xiaomi_sm8250_mod.git`, branch `backport-5.10-bpf`, commit `5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9`.
- Pinned AnyKernel3: `https://github.com/liyafe1997/AnyKernel3.git`, branch `kona`, commit `1ae369a5004c1a577e9d1aa68f49d0c4f8627fc6`.
- Pinned BakaSU (when `root_solution=bakasu-susfs`): `https://raw.githubusercontent.com/Baka-SU/BakaSU/main/kernel/setup.sh`, commit `99ff0a27ca5477180da6d70e7387b91b0a9aa5b7`.
- CI runner & toolchain: `ubuntu-24.04` with `apt` `clang`, `lld`, `gcc-aarch64-linux-gnu`, `binutils-aarch64-linux-gnu`, `gcc-arm-linux-gnueabi`, `binutils-arm-linux-gnueabi`, and `ccache`.
- Shared contract environment variables across workflow and all scripts:
  - `TARGET_DEVICE` (`psyche`)
  - `VARIANT` (`miui` | `aosp`, default `miui`)
  - `SELINUX_MODE` (`permissive` | `enforcing`, default `permissive`)
  - `UNAME_SPOOF` (`5.10.248` | `5.15.178` | `6.6.80` | `off`, default `5.10.248`)
  - `UNAME_SPOOF_EXTENDED` (`true` | `false`, default `false`)
  - `ROOT_SOLUTION` (`none` | `bakasu-susfs`, default `none`)
  - `DEBUG_BRINGUP` (`true` | `false`, default `true`)
  - `UPSTREAM_REPO`, `UPSTREAM_REF` (optional overrides scoped to `backport-5.10-bpf`-compatible trees)
- Line endings: **LF (`\n`) only** in every non-binary file in the repository, enforced by `.gitattributes`.
- AnyKernel3 safety: flashable ZIP writes **only `Image` to `boot`**; it must **never** include `dtb` or `dtbo` or modify `vendor_boot` or `dtbo`.

## Review Focus

1. **Windows CRLF corruption (`\r\n`):** Any `.sh`, `.py`, `.fragment`, `.env`, `.yml`, `.patch`, or `anykernel.sh` saved with CRLF breaks bash shebangs or patchers on `ubuntu-24.04` -> pinned by LF-only test in Task 1 and repo-wide sweep in Task 5.
2. **Silent Kconfig drops & forbidden stock MIUI/cmdline carryovers:** `make olddefconfig` silently dropping `CONFIG_ZRAM_MEMORY_TRACKING` when `DEBUG_FS=n`, or retaining `cgroup_disable=pressure` / `/system/bin/micd` / `CRYPTO_LZ4KD` -> pinned by conditional verification tests in Task 2.
3. **Upstream C anchor drift or non-idempotent re-application:** Running `apply_selinux_permissive.py` or `apply_uname_spoof.py` on an incompatible upstream tree (or running twice) must fail loudly on anchor mismatch or remain idempotent without corrupting C syntax -> pinned by positive, idempotency, and drift-failure tests in Task 3.
4. **Boot Header v3 `vendor_boot` / `dtbo` safety leak:** `anykernel/anykernel.sh` or `package_artifacts.sh` accidentally staging `dtb` or flashing `vendor_boot`/`dtbo` inside the AnyKernel3 ZIP -> pinned by static + packaging layout tests in Task 4.
5. **GitHub Actions shell-injection or input/script mismatch:** Passing `${{ inputs.* }}` directly into `run:` blocks instead of `env:`, or option sets diverging between `build-kernel.yml` and `scripts/build.sh` -> pinned by YAML contract & security tests in Task 5.

---

### Task 1: Project Foundation, Upstream Pinning & Line-Ending Guard

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\.gitattributes`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\.gitignore`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\config\upstream.env`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\patches\always\README.md`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\docs\superpowers\specs\2026-12-18-mi12x-oneui9-kernel-design.md`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\docs\superpowers\plans\2026-12-18-mi12x-oneui9-kernel.md`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests\test_repo_foundation.py`

**Interfaces:**
- Consumes: Approved spec artifact and this plan artifact.
- Produces: `config/upstream.env` defining shell-sourceable keys: `TARGET_DEVICE`, `UPSTREAM_KERNEL_REPO`, `UPSTREAM_KERNEL_BRANCH`, `UPSTREAM_KERNEL_SHA`, `ANYKERNEL_REPO`, `ANYKERNEL_BRANCH`, `ANYKERNEL_SHA`, `BAKASU_SETUP_URL`, `BAKASU_COMMIT`.

- [ ] **Step 1: Write the failing test in `tests/test_repo_foundation.py`**

Create `tests/test_repo_foundation.py` with `TestRepoFoundation(unittest.TestCase)`:
- `test_upstream_env_pins_exact_commits`: parses `config/upstream.env` as `KEY=VALUE` lines and asserts:
  - `TARGET_DEVICE == "psyche"`
  - `UPSTREAM_KERNEL_REPO == "https://github.com/fuxue-linkong/kernel_xiaomi_sm8250_mod.git"`
  - `UPSTREAM_KERNEL_BRANCH == "backport-5.10-bpf"`
  - `UPSTREAM_KERNEL_SHA == "5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9"`
  - `ANYKERNEL_REPO == "https://github.com/liyafe1997/AnyKernel3.git"`
  - `ANYKERNEL_BRANCH == "kona"`
  - `ANYKERNEL_SHA == "1ae369a5004c1a577e9d1aa68f49d0c4f8627fc6"`
  - `BAKASU_COMMIT == "99ff0a27ca5477180da6d70e7387b91b0a9aa5b7"`
- `test_gitattributes_enforces_lf`: asserts `.gitattributes` contains `eol=lf` rules for `*.sh`, `*.py`, `*.fragment`, `*.patch`, `*.env`, `*.yml`, `*.yaml`.
- `test_no_crlf_in_repo_files`: walks repo files (excluding `.git`/`__pycache__`) and asserts `b"\r\n" not in path.read_bytes()` for every text file (pins Review Focus #1).
- `test_specs_and_always_patch_dir_present`: asserts `patches/always/README.md`, `docs/superpowers/specs/2026-12-18-mi12x-oneui9-kernel-design.md`, and `docs/superpowers/plans/2026-12-18-mi12x-oneui9-kernel.md` exist.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_repo_foundation.py" -v`
Expected: FAIL (`FileNotFoundError` for `config/upstream.env` and `.gitattributes`).

- [ ] **Step 3: Create foundation files (LF line endings only)**

- Write `.gitattributes` enforcing `* text=auto eol=lf` plus explicit `eol=lf` for `*.sh`, `*.py`, `*.fragment`, `*.patch`, `*.env`, `*.yml`, `*.yaml`, `*.md`, `*.json`.
- Write `.gitignore` ignoring `work/`, `dist/`, `out/`, `*.zip`, `*.img`, `__pycache__/`, `.pytest_cache/`.
- Write `config/upstream.env` with the exact pinned values from Global Constraints.
- Write `patches/always/README.md` explaining the numbered `*.patch` drop-in convention (`git apply --check && git apply` in lexicographical order) for Phase 2 patches.
- Copy the approved design doc and this plan into `docs/superpowers/specs/` and `docs/superpowers/plans/`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_repo_foundation.py" -v`
Expected: PASS (4 tests OK).

---

### Task 2: Kconfig Fragments, Fragment Applier & Hard-Fail Config Verification

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\configs\oneui9_compat.fragment`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\configs\miui_vendor.fragment`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\configs\debug_bringup.fragment`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\apply_fragment.py`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\verify_config.py`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\configure_kernel.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\verify_config.sh`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests\test_kconfig_pipeline.py`

**Interfaces:**
- Consumes: `config/upstream.env` (`TARGET_DEVICE`), kernel source tree (`arch/arm64/configs/psyche_defconfig`, `scripts/config`).
- Produces:
  - `scripts/apply_fragment.py`:
    - `parse_fragment_line(line: str) -> tuple[str, str, str | None] | None` returning `("enable", sym, None)`, `("module", sym, None)`, `("disable", sym, None)`, `("set-str", sym, val)`, or `("set-val", sym, val)`; raises `ValueError` on malformed non-comment lines.
    - `apply_fragments(config_path: Path, fragment_paths: list[Path], scripts_config: Path | None = None) -> list[list[str]]` (invokes `scripts/config --file <config_path> ...` when `scripts_config` is provided, or directly edits `.config` in-place when `scripts_config is None` for dry/unit testing).
    - CLI: `python3 scripts/apply_fragment.py --config <out/.config> [--scripts-config <src/scripts/config>] <frag1> [frag2 ...]`
  - `scripts/verify_config.py`:
    - `verify_kernel_config(config_path: Path, variant: str, debug_bringup: bool, root_solution: str) -> list[str]` returning a list of failure descriptions (empty list = pass).
    - CLI: `python3 scripts/verify_config.py --config <out/.config> --variant <miui|aosp> --debug-bringup <true|false> --root-solution <none|bakasu-susfs>` (exits `0` on pass, `1` with all failures printed on fail).
  - `scripts/configure_kernel.sh <kernel_dir> <out_dir>`: reads `TARGET_DEVICE`, `VARIANT`, `DEBUG_BRINGUP`, `ROOT_SOLUTION`, `LOCAL_VERSION_SUFFIX`, runs `make psyche_defconfig`, applies fragments + toggles via `apply_fragment.py`, disables `DEBUG_INFO`, runs `make olddefconfig`.
  - `scripts/verify_config.sh <out_dir>`: calls `verify_config.py` with the current `VARIANT`, `DEBUG_BRINGUP`, `ROOT_SOLUTION` env vars.

- [ ] **Step 1: Write the failing tests in `tests/test_kconfig_pipeline.py`**

Create `tests/test_kconfig_pipeline.py` covering:
- `test_fragments_parse_cleanly`: parses all three `.fragment` files with `parse_fragment_line` and asserts zero syntax errors; verifies:
  - `oneui9_compat.fragment` sets `CONFIG_CMDLINE="ramoops_memreserve=4M"`, disables `CONFIG_STATIC_USERMODEHELPER` and `CONFIG_CRYPTO_LZ4KD`, enables `CONFIG_ZRAM_DEF_COMP_LZ4=y`, `CONFIG_ZRAM_WRITEBACK=y`, `CONFIG_EROFS_FS_ZIP=y`, `CONFIG_BLK_DEV_LOOP_MIN_COUNT=32`, `CONFIG_USERFAULTFD=y`, `CONFIG_BPF_LSM=y`, and does **not** set `CONFIG_ZRAM_MEMORY_TRACKING` or `CONFIG_DEBUG_FS`.
  - `miui_vendor.fragment` enables `CONFIG_XIAOMI_MIUI=y`, `CONFIG_SF_BINDER=y`, `CONFIG_MILLET=y`, `CONFIG_MIUI_ZRAM_MEMORY_TRACKING=y`, disables `CONFIG_MI_MEMORY_SYSFS`, and never mentions `/system/bin/micd`.
  - `debug_bringup.fragment` enables `CONFIG_DEBUG_FS=y`, `CONFIG_ZRAM_MEMORY_TRACKING=y`, `CONFIG_PSTORE_RAM=y`, `CONFIG_PRINTK_TIME=y`.
- `test_apply_fragments_updates_config_and_rejects_bad_line`: applies `miui_vendor.fragment` + `oneui9_compat.fragment` + `debug_bringup.fragment` onto a realistic `psyche_defconfig` fixture containing `CONFIG_CMDLINE="cgroup_disable=pressure ramoops_memreserve=4M"` and `CONFIG_STATIC_USERMODEHELPER=y`, asserts resulting `.config` has `CONFIG_CMDLINE="ramoops_memreserve=4M"`, `# CONFIG_STATIC_USERMODEHELPER is not set`, `# CONFIG_CRYPTO_LZ4KD is not set`, `CONFIG_ZRAM_DEF_COMP_LZ4=y`, and asserts `parse_fragment_line("INVALID LINE")` raises `ValueError`.
- `test_verify_config_passes_all_valid_combinations`: constructs valid resolved `.config` fixtures and asserts `verify_kernel_config(...) == []` for `(miui, True, none)`, `(miui, False, none)`, `(miui, False, bakasu-susfs)`, and `(aosp, True, none)`.
- `test_verify_config_fails_loudly_on_drops_and_forbidden_values` (pins Review Focus #2): asserts non-empty failure list for each broken case:
  - missing `CONFIG_MACH_XIAOMI_PSYCHE` or `CONFIG_TECHPACK_CAMERA_XIAOMI_PSYCHE`
  - missing `CONFIG_EROFS_FS_ZIP` or `CONFIG_BPF_LSM`
  - `CONFIG_CMDLINE` still containing `cgroup_disable=pressure`
  - `CONFIG_STATIC_USERMODEHELPER_PATH="/system/bin/micd"` or `CONFIG_STATIC_USERMODEHELPER=y`
  - `CONFIG_CRYPTO_LZ4KD=y`
  - `debug_bringup=True` with missing `CONFIG_ZRAM_MEMORY_TRACKING` or `CONFIG_DEBUG_FS`
  - `debug_bringup=False` with `CONFIG_DEBUG_FS=y`
  - `variant="miui"` with missing `CONFIG_XIAOMI_MIUI`
  - `root_solution="bakasu-susfs"` with missing `CONFIG_KSU` or `CONFIG_KSU_SUSFS`
  - `root_solution="none"` with `CONFIG_KSU=y`

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_kconfig_pipeline.py" -v`
Expected: FAIL (`ModuleNotFoundError` / `FileNotFoundError`).

- [ ] **Step 3: Implement the three Kconfig fragments, Python tools, and shell wrappers**

- Create `configs/oneui9_compat.fragment`, `configs/miui_vendor.fragment`, and `configs/debug_bringup.fragment` with the exact Kconfig symbols specified in Section 2 of the design doc (using verified upstream symbols from `fuxue-linkong@5bb39e9b`).
- Implement `scripts/apply_fragment.py` supporting `=y`, `=m`, `# CONFIG_X is not set`, `="..."`, and integer `=N`, invoking `scripts/config` when provided or editing `.config` directly otherwise.
- Implement `scripts/verify_config.py` validating:
  - Always-required `psyche` drivers: `CONFIG_MACH_XIAOMI_PSYCHE=y`, `CONFIG_TECHPACK_CAMERA_XIAOMI_PSYCHE=y`, `CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=y`, `CONFIG_BOARD_XIAOMI=y`.
  - Always-required One UI 9 / Android 17 symbols: `CONFIG_EROFS_FS=y`, `CONFIG_EROFS_FS_XATTR=y`, `CONFIG_EROFS_FS_POSIX_ACL=y`, `CONFIG_EROFS_FS_SECURITY=y`, `CONFIG_EROFS_FS_ZIP=y`, `CONFIG_EROFS_FS_PCPU_KTHREAD=y`, `CONFIG_F2FS_FS=y`, `CONFIG_F2FS_FS_SECURITY=y`, `CONFIG_F2FS_FS_COMPRESSION=y`, `CONFIG_OVERLAY_FS=y`, `CONFIG_ANDROID_BINDER_IPC=y`, `CONFIG_ANDROID_BINDERFS=y`, `CONFIG_MEMCG=y`, `CONFIG_MEMCG_SWAP=y`, `CONFIG_BLK_CGROUP=y`, `CONFIG_CGROUP_SCHED=y`, `CONFIG_CGROUP_BPF=y`, `CONFIG_BPF_SYSCALL=y`, `CONFIG_BPF_LSM=y`, `CONFIG_BPF_JIT=y`, `CONFIG_BPF_JIT_ALWAYS_ON=y`, `CONFIG_NET_CLS_BPF=y`, `CONFIG_NET_ACT_BPF=y`, `CONFIG_USERFAULTFD=y`, `CONFIG_PSI=y`, `CONFIG_IKCONFIG=y`, `CONFIG_IKCONFIG_PROC=y`, `CONFIG_BLK_DEV_LOOP=y`, `CONFIG_BLK_DEV_LOOP_MIN_COUNT>=32`, `CONFIG_DM_VERITY=y`, `CONFIG_DM_VERITY_FEC=y`, `CONFIG_ZRAM=y`, `CONFIG_ZRAM_DEF_COMP_LZ4=y`, `CONFIG_ZRAM_WRITEBACK=y`, `CONFIG_CRYPTO_ZSTD=y`, `CONFIG_PSTORE=y`, `CONFIG_PSTORE_CONSOLE=y`, `CONFIG_PSTORE_PMSG=y`, `CONFIG_PSTORE_RAM=y`, `CONFIG_SECURITY_SELINUX=y`, `CONFIG_SECURITY_SELINUX_DEVELOP=y`, `CONFIG_SECURITY_SELINUX_BOOTPARAM=y`.
  - Forbidden everywhere: `CONFIG_STATIC_USERMODEHELPER=y`, `CONFIG_CRYPTO_LZ4KD=y`, `CONFIG_LOCALVERSION_AUTO=y`, `cgroup_disable=pressure` inside `CONFIG_CMDLINE`, `/system/bin/micd` anywhere, `ramoops_memreserve=4M` missing from `CONFIG_CMDLINE`.
  - Variant-conditional: `variant=miui` requires `CONFIG_XIAOMI_MIUI=y`, `CONFIG_SF_BINDER=y`, `CONFIG_MILLET=y`, `CONFIG_MIUI_ZRAM_MEMORY_TRACKING=y`, and `CONFIG_MI_MEMORY_SYSFS` disabled; `variant=aosp` requires `CONFIG_XIAOMI_MIUI` disabled and `CONFIG_REKERNEL` disabled.
  - Debug-conditional: `debug_bringup=true` requires `CONFIG_DEBUG_FS=y`, `CONFIG_ZRAM_MEMORY_TRACKING=y`, `CONFIG_PRINTK_TIME=y`; `debug_bringup=false` requires `CONFIG_DEBUG_FS` disabled and `CONFIG_ZRAM_MEMORY_TRACKING` disabled.
  - Root-conditional: `root_solution=bakasu-susfs` requires `CONFIG_KSU=y`, `CONFIG_KSU_SUSFS=y`, `CONFIG_KSU_MANUAL_HOOK=y`; `root_solution=none` requires `CONFIG_KSU` disabled.
- Implement `scripts/configure_kernel.sh` and `scripts/verify_config.sh` (LF-only, `set -euo pipefail`) wiring `make psyche_defconfig` -> `apply_fragment.py` -> root/debug/LTO/localversion toggles -> `make olddefconfig` -> `verify_config.py`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_kconfig_pipeline.py" -v`
Expected: PASS (all tests OK).

---

### Task 3: Anchor-Checked Kernel Patchers & Source/DTS Preparation Scripts

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\patches\optional\apply_selinux_permissive.py`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\patches\optional\apply_uname_spoof.py`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\setup_toolchain.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\fetch_sources.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\apply_patches.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\apply_miui_dts.sh`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests\test_patchers.py`

**Interfaces:**
- Consumes: `config/upstream.env`, upstream kernel source tree (`security/selinux/hooks.c`, `security/selinux/selinuxfs.c`, `kernel/sys.c`, `arch/arm64/boot/dts/vendor/qcom/`).
- Produces:
  - `patches/optional/apply_selinux_permissive.py`:
    - `patch_selinux_permissive(kernel_dir: Path, check_only: bool = False) -> bool` (returns `True` if modified, `False` if already applied; raises `RuntimeError` if exact upstream anchor is missing).
    - CLI: `python3 patches/optional/apply_selinux_permissive.py <kernel_dir> [--check]`
  - `patches/optional/apply_uname_spoof.py`:
    - `VALID_UNAME_MODES = ("5.10.248", "5.15.178", "6.6.80", "off")`
    - `patch_uname_spoof(kernel_dir: Path, mode: str, extended: bool = False, check_only: bool = False) -> bool` (handles all 4 modes + `extended` adding `init`/`apexd`, idempotent on repeated calls, raises `RuntimeError` if upstream `bpfloader` block anchor is missing and `ValueError` on invalid mode).
    - CLI: `python3 patches/optional/apply_uname_spoof.py <kernel_dir> --mode <5.10.248|5.15.178|6.6.80|off> [--extended] [--check]`
  - `scripts/setup_toolchain.sh`: installs Ubuntu 24.04 kernel build packages (`clang`, `lld`, `gcc-aarch64-linux-gnu`, `binutils-aarch64-linux-gnu`, `gcc-arm-linux-gnueabi`, `binutils-arm-linux-gnueabi`, `ccache`, `bc`, `bison`, `flex`, `libssl-dev`, `lz4`, `zip`, `python3`, etc.) and exports/creates a clean toolchain bin dir with `ccache` clang wrapper.
  - `scripts/fetch_sources.sh <work_dir>`: clones `UPSTREAM_KERNEL_REPO` (or `UPSTREAM_REPO`) and checks out exact pinned `UPSTREAM_KERNEL_SHA` (or `UPSTREAM_REF`), plus clones `ANYKERNEL_REPO` at `ANYKERNEL_SHA`.
  - `scripts/apply_patches.sh <kernel_dir>`: applies `patches/always/*.patch` via `git apply --check && git apply`, runs `apply_selinux_permissive.py` if `SELINUX_MODE=permissive`, runs `apply_uname_spoof.py` for configured `UNAME_SPOOF`/`UNAME_SPOOF_EXTENDED`, and runs pinned BakaSU setup + `patch_sucompat.py` if `ROOT_SOLUTION=bakasu-susfs`; records applied patches to `<work_dir>/applied_patches.txt`.
  - `scripts/apply_miui_dts.sh <kernel_dir> [apply|restore]`: backs up `arch/arm64/boot/dts/vendor/qcom` and applies MIUI smart-fps/qsync/panel DTS adjustments safely (scoped so missing non-`psyche` panel files never crash `sed`, while verifying `dsi-panel-l3a-mp-42-02-0a-dsc-cmd.dtsi` exists).

- [ ] **Step 1: Write the failing tests in `tests/test_patchers.py`**

Create `tests/test_patchers.py` using verbatim upstream snippets from `fuxue-linkong@5bb39e9b`:
- `test_selinux_permissive_patches_hooks_and_selinuxfs`: runs `patch_selinux_permissive(tmp_kernel)` and asserts:
  - `hooks.c` forces `selinux_enforcing_boot = 0;` inside `enforcing_setup`
  - `selinuxfs.c` replaces `new_value = !!new_value;` with `new_value = 0;` inside `sel_write_enforce` (so Android 17 `init` gets a clean `length = count` success response without entering enforcing mode)
  - running a second time returns `False` (idempotent, file unchanged)
- `test_selinux_permissive_fails_loudly_on_drifted_anchor` (pins Review Focus #3): passes modified/unrelated `selinuxfs.c` and asserts `RuntimeError` is raised.
- `test_uname_spoof_all_modes_and_extended`: verifies against verbatim upstream `kernel/sys.c`:
  - `mode="5.10.248", extended=False`: validates anchor, leaves `"5.10.248"` intact, no `init`/`apexd` added
  - `mode="5.15.178", extended=False`: updates release string to `"5.15.178"`
  - `mode="6.6.80", extended=True`: updates release string to `"6.6.80"` AND adds `!strncmp(current->comm, "init", 4)` and `!strncmp(current->comm, "apexd", 5)`
  - `mode="off", extended=False`: disables spoof block with `#if 0` guard
  - re-running the same mode is idempotent (`returns False`)
- `test_uname_spoof_fails_on_invalid_mode_or_drifted_anchor` (pins Review Focus #3): asserts `ValueError` for `"9.9.9"` and `RuntimeError` when upstream `bpfloader` block is absent.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_patchers.py" -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement the patchers and source/toolchain/DTS scripts**

- Implement `patches/optional/apply_selinux_permissive.py` using explicit marker comments (`/* psyche-oneui9: force permissive */`) for exact anchor matching and idempotency.
- Implement `patches/optional/apply_uname_spoof.py` using explicit marker comments (`/* psyche-oneui9: uname-spoof-begin */` / `/* psyche-oneui9: uname-spoof-end */`) so switching or re-running modes is cleanly idempotent and anchor drift fails loudly.
- Implement `scripts/setup_toolchain.sh`, `scripts/fetch_sources.sh`, `scripts/apply_patches.sh`, and `scripts/apply_miui_dts.sh` (all LF-only, `set -euo pipefail`, strict input validation).

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_patchers.py" -v`
Expected: PASS (all tests OK).

---

### Task 4: Boot Header v3-Safe AnyKernel3 Overlay, Packaging & Orchestration

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\anykernel\anykernel.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\generate_manifest.py`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\package_artifacts.sh`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\scripts\build.sh`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests\test_packaging.py`

**Interfaces:**
- Consumes: `config/upstream.env`, Tasks 2–3 scripts (`setup_toolchain.sh`, `fetch_sources.sh`, `apply_patches.sh`, `apply_miui_dts.sh`, `configure_kernel.sh`, `verify_config.sh`), compiled outputs (`out/arch/arm64/boot/Image`, `Image.gz`, `dtb`, optional `dtbo.img`, `out/.config`, `out/defconfig`).
- Produces:
  - `anykernel/anykernel.sh`: `psyche`-specific AnyKernel3 script (`device.name1=psyche`, `device.name2=psyche_global`, `device.name3=psyche_in`, `do.devicecheck=1`, `block=boot`, `is_slot_device=auto`, `patch_vbmeta_flag=auto`; stages `Image` only; never writes `vendor_boot`, `dtbo`, or `dtb`).
  - `scripts/generate_manifest.py`:
    - `build_manifest(assets_dir: Path, metadata: dict[str, str], applied_patches: list[str]) -> dict` returning JSON-serializable manifest with `device`, `build_timestamp_utc`, `upstream`, `options`, `applied_patches`, `files` (relative path, size in bytes, `sha256`).
    - `write_manifest_and_checksums(assets_dir: Path, manifest: dict) -> tuple[Path, Path]` writing `build-manifest.json` and `SHA256SUMS` (sorted relative paths, standard `sha256sum` format).
    - CLI: `python3 scripts/generate_manifest.py --assets-dir <dir> --metadata-json <json> [--patches-file <file>]`
  - `scripts/package_artifacts.sh <work_dir> <kernel_dir> <out_dir> <dist_dir>`:
    - Produces `<dist_dir>/AnyKernel3_psyche_oneui9_<variant>_<selinux>_<root>_<uname>_<date>_<shortsha>.zip` containing `anykernel/` tools + our `anykernel/anykernel.sh` + `Image` ONLY (explicitly excluding `dtb` and `dtbo`).
    - Produces `<dist_dir>/raw-boot-assets/` containing `Image`, `Image.gz`, `dtb`, optional `reference-do-not-flash/dtbo.img`, `kernel.config`, `savedefconfig`, `build-manifest.json`, and `SHA256SUMS`.
  - `scripts/build.sh`: end-to-end orchestrator validating all env vars, calling `fetch_sources.sh` -> `apply_patches.sh` -> `apply_miui_dts.sh` (with `trap` restore) -> `configure_kernel.sh` -> `verify_config.sh` -> `make -j$(nproc) Image Image.gz dtbs` -> concatenating `dtb` -> `package_artifacts.sh`.

- [ ] **Step 1: Write the failing tests in `tests/test_packaging.py`**

Create `tests/test_packaging.py` covering:
- `test_anykernel_script_is_boot_header_v3_safe` (pins Review Focus #4): inspects `anykernel/anykernel.sh` and asserts:
  - `block=boot;` and `is_slot_device=auto;` and `device.name1=psyche` are present
  - `flash_boot;` is called
  - no uncommented line references `vendor_boot`, `flash_dtbo`, `dtbo`, or moves `dtb` into `$home/dtb`
- `test_package_script_never_puts_dtb_or_dtbo_in_anykernel_zip` (pins Review Focus #4): inspects `scripts/package_artifacts.sh` and asserts `Image` is staged into the AnyKernel3 working directory while `dtb` and `dtbo.img` are copied ONLY into `raw-boot-assets/` (and `dtbo.img` into `raw-boot-assets/reference-do-not-flash/`).
- `test_generate_manifest_and_checksums`: creates temp `raw-boot-assets/` with mock `Image`, `Image.gz`, `dtb`, `kernel.config`, `savedefconfig`, `reference-do-not-flash/dtbo.img`, runs `build_manifest` + `write_manifest_and_checksums`, and asserts valid JSON, exact SHA-256 digests matching `hashlib.sha256`, every file present in both `build-manifest.json` and `SHA256SUMS`, and `build-manifest.json` / `SHA256SUMS` excluded from self-hashing loops.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_packaging.py" -v`
Expected: FAIL (`FileNotFoundError` / `ModuleNotFoundError`).

- [ ] **Step 3: Implement `anykernel/anykernel.sh`, `scripts/generate_manifest.py`, `scripts/package_artifacts.sh`, and `scripts/build.sh`**

- Write `anykernel/anykernel.sh` strictly Boot Header v3-safe (checks `psyche`, `psyche_global`, `psyche_in`, prints build banner injected at packaging time from `build.info`, runs `split_boot` + `flash_boot` for `Image` only, never modifies `vendor_boot` or `dtbo`).
- Implement `scripts/generate_manifest.py` using stdlib `hashlib`, `json`, `datetime`, `argparse`.
- Implement `scripts/package_artifacts.sh` producing the AnyKernel3 ZIP (`zip -r0` matching upstream for fast recovery decompression) and `raw-boot-assets/` + invoking `generate_manifest.py`.
- Implement `scripts/build.sh` validating `VARIANT`, `SELINUX_MODE`, `UNAME_SPOOF`, `UNAME_SPOOF_EXTENDED`, `ROOT_SOLUTION`, `DEBUG_BRINGUP` before doing any work, orchestrating every step cleanly with `trap` cleanup.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_packaging.py" -v`
Expected: PASS (all tests OK).

---

### Task 5: GitHub Actions Workflow, Documentation & Full-Repo Integration Verification

**Files:**
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\.github\workflows\build-kernel.yml`
- Create: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\README.md`
- Test: `C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests\test_workflow_and_repo.py`

**Interfaces:**
- Consumes: `scripts/setup_toolchain.sh`, `scripts/build.sh`, `tests/` suite, `config/upstream.env`.
- Produces:
  - `.github/workflows/build-kernel.yml`:
    - Triggers: `workflow_dispatch` with exact inputs (`variant`, `selinux_mode`, `uname_spoof`, `uname_spoof_extended`, `root_solution`, `debug_bringup`, `upstream_repo`, `upstream_ref`, `publish_release`) + `push` on tags `v*`.
    - Job 1 (`validate`): runs `python3 -m unittest discover -s tests -v` as a fast fail-early gate.
    - Job 2 (`build`, `needs: validate`, `runs-on: ubuntu-24.04`): frees runner disk space, checks out repo, caches `ccache`, runs `scripts/setup_toolchain.sh`, runs `scripts/build.sh` passing all inputs strictly via `env:`, uploads AnyKernel3 ZIP artifact and `raw-boot-assets` artifact separately (`retention-days: 30`), appends build summary + SHA-256 checksums to `$GITHUB_STEP_SUMMARY`, and publishes a GitHub Release on `v*` tags or when `publish_release=true`.
  - `README.md`: plain-English guide covering (1) what this repo builds & Boot Header v3 safety notes, (2) how to push to GitHub from Windows (GitHub Desktop, GitHub Web upload, or Git CLI), (3) how to run a GitHub Actions build and choose every dropdown option, (4) how to test-flash on stock `psyche` and pull `/sys/fs/pstore/console-ramoops-0` logs, (5) how to hand `raw-boot-assets/` into Phase 2 (`topaz` One UI 9 -> stock `psyche` fastboot ROM), and (6) how to add Phase-2 patches to `patches/always/`.

- [ ] **Step 1: Write the failing tests in `tests/test_workflow_and_repo.py`**

Create `tests/test_workflow_and_repo.py` covering:
- `test_workflow_yaml_parses_and_matches_spec_inputs` (pins Review Focus #5): loads `.github/workflows/build-kernel.yml` with `yaml.safe_load`, verifies:
  - `on.workflow_dispatch.inputs` contains exact keys and defaults: `variant` (`miui`, options `["miui", "aosp"]`), `selinux_mode` (`permissive`, options `["permissive", "enforcing"]`), `uname_spoof` (`5.10.248`, options `["5.10.248", "5.15.178", "6.6.80", "off"]`), `uname_spoof_extended` (`false`), `root_solution` (`none`, options `["none", "bakasu-susfs"]`), `debug_bringup` (`true`), `upstream_repo`, `upstream_ref`, `publish_release` (`false`)
  - build job runs on `ubuntu-24.04` and depends on `validate`
  - uploads two distinct artifacts (AnyKernel3 ZIP and `raw-boot-assets`)
- `test_workflow_never_interpolates_inputs_in_run_blocks` (pins Review Focus #5): inspects every `step.get("run", "")` across all jobs and asserts neither `${{ inputs.` nor `${{ github.event.inputs.` appears inside any `run:` script (all user inputs flow through `env:`).
- `test_all_referenced_scripts_and_files_exist`: asserts every `scripts/...` path invoked in `build-kernel.yml` exists on disk, every `.py` file compiles cleanly with `py_compile`, every `.sh` file starts with `#!/usr/bin/env bash` (except `anykernel/anykernel.sh`, which is sourced by AnyKernel3's `update-binary` and keeps standard AnyKernel3 header) and contains `set -euo pipefail`, and zero files anywhere in the repo contain `\r\n` CRLF bytes (pins Review Focus #1 across the completed repo).
- `test_readme_covers_required_sections`: asserts `README.md` covers pushing to GitHub, triggering Actions, Boot Header v3 / `vendor_boot` / `dtbo` safety, `pstore` log capture, and Phase 2 handoff.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -p "test_workflow_and_repo.py" -v`
Expected: FAIL (`FileNotFoundError` for `.github/workflows/build-kernel.yml`).

- [ ] **Step 3: Implement `.github/workflows/build-kernel.yml` and `README.md`**

- Write `.github/workflows/build-kernel.yml` matching all verified workflow inputs, `env:` passing, disk cleanup, `ccache`, `validate` + `build` jobs, dual artifact uploads, `$GITHUB_STEP_SUMMARY`, and optional GitHub Release creation (`contents: write` scoped cleanly).
- Write `README.md` with clear, copy-pasteable Windows push instructions, Actions input table, Boot Header v3 safety explanation, `pstore` debugging commands, and Phase 2 handoff instructions.

- [ ] **Step 4: Run the full test suite and verify everything passes**

Run: `python -m unittest discover -s C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel\tests -v`
Expected: PASS (all 5 test modules green, 0 failures, 0 errors).

---

## Self-Review Checklist (Completed)

1. **Spec coverage:** Every goal, toggle, Kconfig symbol, patcher, Boot Header v3 constraint, dual artifact bundle, verification gate, and documentation requirement in [mi12x-oneui9-kernel-design.md](file:///C:/Users/Admin/.gemini/antigravity/brain/8fd900d1-5e46-4963-8bf4-815259734f1d/mi12x-oneui9-kernel-design.md) maps to Tasks 1–5.
2. **Step scan:** Every step specifies exact file paths, exact pinned values, exact signatures/CLI contracts, and concrete assertions; zero placeholders or transcripts.
3. **Type & contract consistency:** All environment variable names (`TARGET_DEVICE`, `VARIANT`, `SELINUX_MODE`, `UNAME_SPOOF`, `UNAME_SPOOF_EXTENDED`, `ROOT_SOLUTION`, `DEBUG_BRINGUP`, `UPSTREAM_REPO`, `UPSTREAM_REF`) and CLI interfaces match identically across Tasks 1–5.
4. **Review Focus:** All 5 high-risk failure modes are explicitly pinned by automated tests inside their owning tasks.
5. **Proportion:** Compact, readable 5-task blueprint without code bloat.
