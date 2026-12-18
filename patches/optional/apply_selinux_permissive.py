#!/usr/bin/env python3
"""Anchor-checked SELinux bring-up permissive patcher for psyche 4.19 kernel.

Forces SELinux to stay in permissive mode during Phase 2 cross-OEM ROM bring-up
even if the bootloader passes enforcing=1 or Android 17 second-stage init writes
'1' to /sys/fs/selinux/enforce. SELinux remains initialized and logs all
avc: denied records so real sepolicy rules can be authored for release builds.
"""

from __future__ import annotations

import argparse
import pathlib
import sys


HOOKS_ANCHOR = (
    "\tif (!kstrtoul(str, 0, &enforcing))\n"
    "\t\tselinux_enforcing_boot = enforcing ? 1 : 0;\n"
)
HOOKS_PATCHED = (
    "\tif (!kstrtoul(str, 0, &enforcing))\n"
    "\t\tselinux_enforcing_boot = 0; /* psyche-oneui9: force permissive */\n"
)

SELINUXFS_ANCHOR = (
    "\tif (sscanf(page, \"%d\", &new_value) != 1)\n"
    "\t\tgoto out;\n"
    "\n"
    "\tnew_value = !!new_value;\n"
)
SELINUXFS_PATCHED = (
    "\tif (sscanf(page, \"%d\", &new_value) != 1)\n"
    "\t\tgoto out;\n"
    "\n"
    "\tnew_value = 0; /* psyche-oneui9: force permissive */\n"
)


def _patch_file(path: pathlib.Path, anchor: str, replacement: str, check_only: bool) -> bool:
    if not path.is_file():
        raise RuntimeError(f"Expected kernel source file not found: {path}")

    text = path.read_text(encoding="utf-8")
    if replacement in text:
        return False

    occurrences = text.count(anchor)
    if occurrences != 1:
        raise RuntimeError(
            f"Anchor mismatch in {path}: expected exactly 1 occurrence, found {occurrences}. "
            "Verify upstream kernel matches fuxue-linkong backport-5.10-bpf lineage."
        )

    if not check_only:
        updated = text.replace(anchor, replacement, 1)
        path.write_bytes(updated.encode("utf-8"))
    return True


def patch_selinux_permissive(kernel_dir: pathlib.Path, check_only: bool = False) -> bool:
    """Apply or verify the SELinux bring-up permissive patch inside kernel_dir."""
    hooks_path = kernel_dir / "security" / "selinux" / "hooks.c"
    selinuxfs_path = kernel_dir / "security" / "selinux" / "selinuxfs.c"

    # Validate both anchors before mutating either file so failures never half-patch.
    hooks_needs = _patch_file(hooks_path, HOOKS_ANCHOR, HOOKS_PATCHED, check_only=True)
    selinuxfs_needs = _patch_file(selinuxfs_path, SELINUXFS_ANCHOR, SELINUXFS_PATCHED, check_only=True)

    if check_only or (not hooks_needs and not selinuxfs_needs):
        return hooks_needs or selinuxfs_needs

    if hooks_needs:
        _patch_file(hooks_path, HOOKS_ANCHOR, HOOKS_PATCHED, check_only=False)
    if selinuxfs_needs:
        _patch_file(selinuxfs_path, SELINUXFS_ANCHOR, SELINUXFS_PATCHED, check_only=False)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply anchor-checked SELinux permissive bring-up patch.")
    parser.add_argument("kernel_dir", type=pathlib.Path, help="Path to checked-out kernel source")
    parser.add_argument("--check", action="store_true", help="Verify anchors without modifying files")
    args = parser.parse_args(argv)

    changed = patch_selinux_permissive(args.kernel_dir, check_only=args.check)
    if args.check:
        state = "would apply" if changed else "already applied"
        print(f"OK: SELinux permissive patch check passed ({state}).")
    else:
        state = "applied" if changed else "already applied (no-op)"
        print(f"OK: SELinux permissive patch {state}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
