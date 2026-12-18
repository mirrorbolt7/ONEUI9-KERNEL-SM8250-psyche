# Xiaomi 12X (`psyche`) — One UI 9 Kernel Builder

Push-ready GitHub Actions repository that compiles a Linux **4.19** (`sm8250`) kernel for the **Xiaomi 12X** (`psyche`, Snapdragon 870) specifically tuned to run a **One UI 9 (Android 17)** port (such as a `topaz` One UI 9 port) on top of the **stock `psyche` fastboot ROM vendor (MIUI/HyperOS)**.

---

## Why This Repo Is Built This Way

- **Stock `psyche` hardware & display preservation (`variant=miui`):** Stock Xiaomi 12X MIUI/HyperOS vendor requires Xiaomi's MIUI display (`L3A` / `dsi-panel-l3a-mp-42-02-0a-dsc-cmd.dtsi`), FOD, touch, camera, and vendor power drivers. Flashing an AOSP `sm8250` kernel onto stock MIUI/HyperOS vendor causes a black screen.
- **Boot Header v3 safety (`boot` vs `vendor_boot` vs `dtbo`):** Xiaomi 12X is a **Virtual A/B Boot Header v3** device:
  - `boot` holds the kernel `Image`.
  - `vendor_boot` holds `dtb`, vendor ramdisk, and stock recovery ramdisk.
  - `dtbo` holds the display/hardware device-tree overlay.
  - Therefore, the generated **AnyKernel3 ZIP flashes ONLY `Image` into `boot`** and **never touches `vendor_boot` or `dtbo`** (protecting stock recovery and preventing the SM8250 lockscreen max-brightness bug). Compiled `dtb` and reference `dtbo.img` are exported separately in `raw-boot-assets/` for Phase 2 inspection/repacking.
- **5.10 eBPF backport & Android 17 / One UI 9 Kconfig layer:** Pinned to [`fuxue-linkong/kernel_xiaomi_sm8250_mod`](https://github.com/fuxue-linkong/kernel_xiaomi_sm8250_mod) (`backport-5.10-bpf` @ `5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9`) and layered with curated Kconfig fragments:
  - Removes `cgroup_disable=pressure` from `CONFIG_CMDLINE` while preserving `ramoops_memreserve=4M` so Android 17 `lmkd` / Memory Limiter gets full PSI/cgroup pressure.
  - Disables `CONFIG_STATIC_USERMODEHELPER` (avoiding MIUI's `/system/bin/micd`, which does not exist in One UI 9).
  - Uses standard `LZ4` ZRAM + `ZSTD` + `CONFIG_ZRAM_WRITEBACK=y` (drops buggy `LZ4KD`) for Samsung RAM Plus compatibility.
  - Guarantees `EROFS` (+ `ZIP`, `XATTR`, `POSIX_ACL`, `SECURITY`), `F2FS` (+ compression), `OverlayFS`, `BinderFS`, `USERFAULTFD`, `MEMCG`, `CGROUP_BPF`, `BPF_SYSCALL`, `BPF_LSM`, `BLK_DEV_LOOP_MIN_COUNT=32` (APEX mounts), `DM_VERITY`, and `pstore`/`ramoops`.
- **Hard-fail Kconfig verification:** `scripts/verify_config.sh` runs immediately after `make olddefconfig` and fails the build if any mandatory `psyche` driver or One UI 9 option was silently dropped.

---

## 1. Push This Repository to GitHub (from Windows)

Create a new empty repository on GitHub (for example, `mi12x-oneui9-kernel`), then push this folder using whichever option you prefer:

### Option A: GitHub Desktop (easiest if Git CLI isn't installed)
1. Install [GitHub Desktop](https://desktop.github.com/) and sign in.
2. Choose **File -> Add Local Repository** and pick this folder (`mi12x-oneui9-kernel`).
3. If prompted that it is not yet a Git repository, click **Create a repository**, commit all files, and click **Publish repository**.

### Option B: Git CLI (after installing [Git for Windows](https://git-scm.com/download/win))
```powershell
cd C:\Users\Admin\.gemini\antigravity\scratch\mi12x-oneui9-kernel
git init -b main
git add .
git commit -m "feat: initial Xiaomi 12X (psyche) One UI 9 kernel builder"
git remote add origin https://github.com/<YOUR_USERNAME>/mi12x-oneui9-kernel.git
git push -u origin main
```

### Option C: GitHub Web Upload
1. Create an empty repo on GitHub with a README or blank.
2. Upload the folders and files while preserving the directory structure (`.github/workflows/build-kernel.yml`, `config/`, `configs/`, `patches/`, `anykernel/`, `scripts/`, `tests/`, `.gitattributes`).

> **Important:** `.gitattributes` enforces Unix `LF` line endings for all scripts, configs, patches, and workflows so Linux GitHub Actions runners never fail on Windows `CRLF`.

---

## 2. Trigger a Kernel Build in GitHub Actions

1. Open your repository on GitHub and go to the **Actions** tab.
2. Select **Build Xiaomi 12X (psyche) One UI 9 Kernel** on the left.
3. Click **Run workflow** and pick your build options:

| Input | Default | Choices | When to Change |
|---|---|---|---|
| `variant` | `miui` | `miui`, `aosp` | Keep `miui` for stock `psyche` fastboot vendor. Use `aosp` only if switching to an AOSP vendor base. |
| `selinux_mode` | `permissive` | `permissive`, `enforcing` | Keep `permissive` during Phase 2 bring-up (prevents Android 17 `init` from locking enforcing mode while still logging `avc: denied`). Switch to `enforcing` once custom sepolicy is finalized. |
| `uname_spoof` | `5.10.248` | `5.10.248`, `5.15.178`, `6.6.80`, `off` | Controls spoofed kernel release for `bpfloader`, `netbpfload`, `netd`, `uprobestats`. Try `5.15.178` or `6.6.80` if One UI 9's `NetBpfLoad` rejects `5.10.248`. |
| `uname_spoof_extended` | `false` | `true`, `false` | Enable if `topaz` One UI 9 `init` or `apexd` also checks kernel version. |
| `root_solution` | `none` | `none`, `bakasu-susfs` | Keep `none` for clean bring-up (also compatible with APatch). Pick `bakasu-susfs` for built-in BakaSU + SuSFS v2.4.0. |
| `debug_bringup` | `true` | `true`, `false` | Enables `DEBUG_FS`, `ZRAM_MEMORY_TRACKING`, and `PRINTK_TIME`. Set `false` for daily-driver release builds (`pstore`/`ramoops` remains active). |
| `upstream_repo` / `upstream_ref` | *(blank)* | URL / branch or SHA | Leave blank to use pinned `config/upstream.env`. Overrides must stay on `backport-5.10-bpf`-compatible forks. |
| `publish_release` | `false` | `true`, `false` | Set `true` (or push a `v*` git tag) to publish a GitHub Release alongside workflow artifacts. |

4. When the run turns green, download both artifacts from the bottom of the workflow summary:
   - **`psyche-oneui9-anykernel3-...`**: Contains the Boot Header v3-safe flashable `AnyKernel3_*.zip` and `AnyKernel3_SHA256SUMS.txt`.
   - **`psyche-oneui9-raw-boot-assets-...`**: Contains `Image`, `Image.gz`, `dtb`, `kernel.config`, `savedefconfig`, `build-manifest.json`, `SHA256SUMS`, and `reference-do-not-flash/dtbo.img`.

---

## 3. Pre-Port Sanity Test on Stock `psyche` & Pulling `pstore` Logs

Before starting Phase 2, verify your built kernel boots cleanly on your stock `psyche` fastboot ROM:
1. Back up your current `boot` partition in TWRP/OrangeFox (or keep stock `boot.img` from your fastboot ROM ready for `fastboot flash boot_a boot.img` / `boot_b`).
2. Flash `AnyKernel3_psyche_oneui9_miui_*.zip` in recovery. It updates **only `boot` (`Image`)** and leaves `vendor_boot` and `dtbo` untouched.
3. Boot to system and verify display, brightness, FOD, touch, Wi-Fi, camera, audio, and `uname -r`.

If a test build (or a Phase 2 One UI 9 boot attempt) panics or reboots to recovery before ADB comes up, reboot directly into recovery and pull the kernel `pstore` logs:
```bash
adb pull /sys/fs/pstore/console-ramoops-0 ./console-ramoops-0.log
adb pull /sys/fs/pstore/pmsg-ramoops-0 ./pmsg-ramoops-0.log
```
Because `ramoops_memreserve=4M` and `CONFIG_PSTORE_RAM=y` are always enabled, those files contain the exact pre-reboot `dmesg` and userspace log ring buffer.

---

## 4. Phase 2 Handoff (`topaz` One UI 9 -> Stock `psyche` Fastboot ROM)

When you are ready for Phase 2 (porting the `topaz` One UI 9 ROM onto your stock `psyche` fastboot ROM):
1. Download the **`raw-boot-assets`** artifact from your green CI run.
2. Use `raw-boot-assets/Image` when repacking `psyche`'s stock `boot.img` (Boot Header v3 — keep stock `OS_PATCH_LEVEL` matching the ROM so Keymaster unlocks userdata cleanly).
3. Keep stock `psyche` `vendor_boot.img` and `dtbo.img` untouched unless Phase 2 logs prove a device-tree change is required (if a `vendor_boot.img` DTB update is ever needed, `raw-boot-assets/dtb` is already compiled and checksummed).
4. Whenever Phase 2 `console-ramoops-0` / `logcat` reveals a kernel-level fix needed by One UI 9:
   - Drop a numbered unified diff (`0001-description.patch`) into `patches/always/`, push, and re-run the workflow.
   - `scripts/apply_patches.sh` automatically checks and applies every `patches/always/*.patch` in order and records it in `raw-boot-assets/build-manifest.json`.

---

## 5. Running Local Validation Tests

Before pushing edits to configs, patchers, scripts, or workflows, run the local test suite (requires Python 3 + PyYAML):

```powershell
python -m unittest discover -s tests -v
```

This verifies:
- Pinned upstream commit SHAs in `config/upstream.env`
- Kconfig fragment parsing and hard-fail `verify_config.py` rules across all variant/debug/root combinations
- SELinux permissive and `uname` spoof patchers against verbatim upstream `5bb39e9b` source anchors (including idempotency and drift failure)
- Boot Header v3 `vendor_boot`/`dtbo` safety in `anykernel/anykernel.sh` and `scripts/package_artifacts.sh`
- `build-manifest.json` + `SHA256SUMS` generation
- GitHub Actions YAML schema, input/script alignment, shell-injection safety, Python compilation, and repo-wide LF line endings
