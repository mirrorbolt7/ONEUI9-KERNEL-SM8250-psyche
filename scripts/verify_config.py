#!/usr/bin/env python3
"""Hard-fail Kconfig verifier for Xiaomi 12X (psyche) One UI 9 kernel builds."""

from __future__ import annotations

import argparse
import pathlib
import re
import sys


_DISABLE_RE = re.compile(r"^#\s*(CONFIG_[A-Za-z0-9_]+)\s+is\s+not\s+set\s*$")
_ASSIGN_RE = re.compile(r"^(CONFIG_[A-Za-z0-9_]+)=(.*)$")

ALWAYS_REQUIRED_Y = (
    # Xiaomi 12X (psyche) core hardware drivers
    "CONFIG_BOARD_XIAOMI",
    "CONFIG_MACH_XIAOMI_PSYCHE",
    "CONFIG_TECHPACK_CAMERA_XIAOMI_PSYCHE",
    "CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE",
    # Filesystems & block/verity
    "CONFIG_EROFS_FS",
    "CONFIG_EROFS_FS_XATTR",
    "CONFIG_EROFS_FS_POSIX_ACL",
    "CONFIG_EROFS_FS_SECURITY",
    "CONFIG_EROFS_FS_ZIP",
    "CONFIG_EROFS_FS_PCPU_KTHREAD",
    "CONFIG_F2FS_FS",
    "CONFIG_F2FS_FS_SECURITY",
    "CONFIG_F2FS_FS_COMPRESSION",
    "CONFIG_OVERLAY_FS",
    "CONFIG_BLK_DEV_LOOP",
    "CONFIG_DM_VERITY",
    "CONFIG_DM_VERITY_FEC",
    # Android 17 / One UI 9 IPC, memory, cgroup, ZRAM
    "CONFIG_ANDROID_BINDER_IPC",
    "CONFIG_ANDROID_BINDERFS",
    "CONFIG_USERFAULTFD",
    "CONFIG_PSI",
    "CONFIG_MEMCG",
    "CONFIG_MEMCG_SWAP",
    "CONFIG_BLK_CGROUP",
    "CONFIG_CGROUP_SCHED",
    "CONFIG_CGROUP_BPF",
    "CONFIG_ZRAM",
    "CONFIG_ZRAM_DEF_COMP_LZ4",
    "CONFIG_ZRAM_WRITEBACK",
    "CONFIG_CRYPTO_ZSTD",
    # 5.10-backported eBPF & LSM
    "CONFIG_BPF_SYSCALL",
    "CONFIG_BPF_LSM",
    "CONFIG_BPF_JIT",
    "CONFIG_BPF_JIT_ALWAYS_ON",
    "CONFIG_NET_CLS_BPF",
    "CONFIG_NET_ACT_BPF",
    # Diagnostics & SELinux
    "CONFIG_IKCONFIG",
    "CONFIG_IKCONFIG_PROC",
    "CONFIG_PSTORE",
    "CONFIG_PSTORE_CONSOLE",
    "CONFIG_PSTORE_PMSG",
    "CONFIG_PSTORE_RAM",
    "CONFIG_SECURITY_SELINUX",
    "CONFIG_SECURITY_SELINUX_DEVELOP",
    "CONFIG_SECURITY_SELINUX_BOOTPARAM",
)

ALWAYS_FORBIDDEN_ENABLED = (
    "CONFIG_STATIC_USERMODEHELPER",
    "CONFIG_CRYPTO_LZ4KD",
    "CONFIG_LOCALVERSION_AUTO",
)

MIUI_REQUIRED_Y = (
    "CONFIG_XIAOMI_MIUI",
    "CONFIG_SF_BINDER",
    "CONFIG_MILLET",
    "CONFIG_MIUI_ZRAM_MEMORY_TRACKING",
)

DEBUG_BRINGUP_REQUIRED_Y = (
    "CONFIG_DEBUG_FS",
    "CONFIG_ZRAM_MEMORY_TRACKING",
    "CONFIG_PRINTK_TIME",
)

BAKASU_REQUIRED_Y = (
    "CONFIG_KSU",
    "CONFIG_KSU_SUSFS",
)


def parse_kernel_config(config_path: pathlib.Path) -> dict[str, str]:
    """Return mapping of CONFIG_* -> value ('n' when explicitly not set)."""
    parsed: dict[str, str] = {}
    for raw in config_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        m_dis = _DISABLE_RE.match(line)
        if m_dis:
            parsed[m_dis.group(1)] = "n"
            continue
        m_set = _ASSIGN_RE.match(line)
        if m_set:
            parsed[m_set.group(1)] = m_set.group(2).strip()
    return parsed


def _unquote(val: str) -> str:
    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        return val[1:-1]
    return val


def verify_kernel_config(
    config_path: pathlib.Path,
    variant: str,
    debug_bringup: bool,
    root_solution: str,
) -> list[str]:
    """Validate resolved .config against psyche + One UI 9 invariants."""
    if variant not in ("miui", "aosp"):
        raise ValueError(f"Unsupported variant: {variant!r}")
    if root_solution not in ("none", "bakasu-susfs"):
        raise ValueError(f"Unsupported root_solution: {root_solution!r}")

    raw_text = config_path.read_text(encoding="utf-8")
    cfg = parse_kernel_config(config_path)
    failures: list[str] = []

    def require_y(sym: str, reason: str) -> None:
        if cfg.get(sym) != "y":
            failures.append(f"{sym} must be 'y' ({reason}), got {cfg.get(sym)!r}")

    def require_disabled(sym: str, reason: str) -> None:
        val = cfg.get(sym)
        if val not in (None, "n"):
            failures.append(f"{sym} must be disabled ({reason}), got {val!r}")

    for sym in ALWAYS_REQUIRED_Y:
        require_y(sym, "mandatory psyche/One UI 9 requirement")

    for sym in ALWAYS_FORBIDDEN_ENABLED:
        require_disabled(sym, "forbidden in One UI 9 kernel")

    if "/system/bin/micd" in raw_text:
        failures.append("Found forbidden MIUI binary path '/system/bin/micd' in .config")

    cmdline = _unquote(cfg.get("CONFIG_CMDLINE", ""))
    if "cgroup_disable=pressure" in cmdline:
        failures.append(
            f"CONFIG_CMDLINE must not contain 'cgroup_disable=pressure', got {cmdline!r}"
        )
    if "ramoops_memreserve=4M" not in cmdline:
        failures.append(
            f"CONFIG_CMDLINE must preserve 'ramoops_memreserve=4M', got {cmdline!r}"
        )

    loop_raw = cfg.get("CONFIG_BLK_DEV_LOOP_MIN_COUNT")
    try:
        loop_count = int(loop_raw) if loop_raw is not None else -1
    except ValueError:
        loop_count = -1
    if loop_count < 32:
        failures.append(
            f"CONFIG_BLK_DEV_LOOP_MIN_COUNT must be >= 32 for APEX mounts, got {loop_raw!r}"
        )

    if variant == "miui":
        for sym in MIUI_REQUIRED_Y:
            require_y(sym, "required for stock psyche MIUI/HyperOS vendor")
        require_disabled("CONFIG_MI_MEMORY_SYSFS", "disabled on MIUI builds")
    else:
        require_disabled("CONFIG_XIAOMI_MIUI", "disabled on AOSP variant")
        require_disabled("CONFIG_REKERNEL", "disabled on AOSP variant (requires MILLET)")

    if debug_bringup:
        for sym in DEBUG_BRINGUP_REQUIRED_Y:
            require_y(sym, "required when DEBUG_BRINGUP=true")
    else:
        require_disabled("CONFIG_DEBUG_FS", "must stay off when DEBUG_BRINGUP=false")
        require_disabled(
            "CONFIG_ZRAM_MEMORY_TRACKING",
            "depends on DEBUG_FS and must stay off when DEBUG_BRINGUP=false",
        )

    if root_solution == "bakasu-susfs":
        for sym in BAKASU_REQUIRED_Y:
            require_y(sym, "required when ROOT_SOLUTION=bakasu-susfs")
        require_disabled(
            "CONFIG_KSU_MANUAL_HOOK",
            "mutually exclusive with CONFIG_KSU_SUSFS in BakaSU hook choice",
        )
        require_disabled(
            "CONFIG_KSU_TRACEPOINT_HOOK",
            "mutually exclusive with CONFIG_KSU_SUSFS in BakaSU hook choice",
        )
    else:
        require_disabled("CONFIG_KSU", "must stay off when ROOT_SOLUTION=none")

    return failures


def _parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    raise argparse.ArgumentTypeError(f"Expected boolean string, got {value!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify resolved psyche One UI 9 kernel .config.")
    parser.add_argument("--config", required=True, type=pathlib.Path)
    parser.add_argument("--variant", required=True, choices=("miui", "aosp"))
    parser.add_argument("--debug-bringup", required=True, type=_parse_bool)
    parser.add_argument("--root-solution", required=True, choices=("none", "bakasu-susfs"))
    args = parser.parse_args(argv)

    failures = verify_kernel_config(
        args.config,
        variant=args.variant,
        debug_bringup=args.debug_bringup,
        root_solution=args.root_solution,
    )
    if failures:
        print(f"ERROR: Kernel config verification failed ({len(failures)} issue(s)):", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"OK: Kernel .config verified for psyche "
        f"(variant={args.variant}, debug_bringup={args.debug_bringup}, root={args.root_solution})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
