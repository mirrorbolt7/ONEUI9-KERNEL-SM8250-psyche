#!/usr/bin/env python3
"""Anchor-checked targeted newuname release spoofer for Android 17 / One UI 9.

Operates on fuxue-linkong/kernel_xiaomi_sm8250_mod (backport-5.10-bpf) kernel/sys.c.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys


VALID_UNAME_MODES = ("5.10.248", "5.15.178", "6.6.80", "off")

BEGIN_MARKER = "\t/* psyche-oneui9: uname-spoof-begin */\n"
END_MARKER = "\t/* psyche-oneui9: uname-spoof-end */\n"

UPSTREAM_BLOCK = (
    '\tif (!strncmp(current->comm, "bpfloader", 9) ||\n'
    '\t    !strncmp(current->comm, "netbpfload", 10) ||\n'
    '\t    !strncmp(current->comm, "netd", 4) ||\n'
    '\t    !strncmp(current->comm, "uprobestats", 11)) {\n'
    '\t\tstrcpy(tmp.release, "5.10.248");\n'
    '\t\tpr_debug("fake uname: %s release=%s\\n",\n'
    '\t\t\t current->comm, tmp.release);\n'
    '\t}\n'
)

_MANAGED_RE = re.compile(
    re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER),
    flags=re.DOTALL,
)


def _render_block(mode: str, extended: bool) -> str:
    if mode == "off":
        return (
            BEGIN_MARKER
            + "#if 0 /* psyche-oneui9: uname spoof disabled */\n"
            + UPSTREAM_BLOCK
            + "#endif\n"
            + END_MARKER
        )

    comms = [
        ("bpfloader", 9),
        ("netbpfload", 10),
        ("netd", 4),
        ("uprobestats", 11),
    ]
    if extended:
        comms.extend([("init", 4), ("apexd", 5)])

    cond_lines = []
    for idx, (name, length) in enumerate(comms):
        prefix = "\tif (" if idx == 0 else "\t    "
        suffix = ") {" if idx == len(comms) - 1 else " ||"
        cond_lines.append(f'{prefix}!strncmp(current->comm, "{name}", {length}){suffix}')

    body = (
        "\n".join(cond_lines)
        + "\n"
        + f'\t\tstrcpy(tmp.release, "{mode}");\n'
        + '\t\tpr_debug("fake uname: %s release=%s\\n",\n'
        + "\t\t\t current->comm, tmp.release);\n"
        + "\t}\n"
    )
    return BEGIN_MARKER + body + END_MARKER


def patch_uname_spoof(
    kernel_dir: pathlib.Path,
    mode: str,
    extended: bool = False,
    check_only: bool = False,
) -> bool:
    """Update or disable the targeted newuname spoof block in kernel/sys.c."""
    if mode not in VALID_UNAME_MODES:
        raise ValueError(f"Unsupported uname spoof mode {mode!r}; valid: {VALID_UNAME_MODES}")

    sys_c = kernel_dir / "kernel" / "sys.c"
    if not sys_c.is_file():
        raise RuntimeError(f"Expected kernel source file not found: {sys_c}")

    text = sys_c.read_text(encoding="utf-8")
    desired = _render_block(mode, extended)

    managed_matches = list(_MANAGED_RE.finditer(text))
    if len(managed_matches) == 1:
        current = managed_matches[0].group(0)
        if current == desired:
            return False
        if not check_only:
            updated = text[: managed_matches[0].start()] + desired + text[managed_matches[0].end() :]
            sys_c.write_bytes(updated.encode("utf-8"))
        return True
    if len(managed_matches) > 1:
        raise RuntimeError(f"Multiple managed uname-spoof blocks found in {sys_c}")

    upstream_count = text.count(UPSTREAM_BLOCK)
    if upstream_count != 1:
        raise RuntimeError(
            f"Upstream bpfloader uname anchor mismatch in {sys_c}: found {upstream_count} occurrences. "
            "Verify upstream kernel matches fuxue-linkong backport-5.10-bpf lineage."
        )

    if mode == "5.10.248" and not extended:
        # Upstream block already implements exact 5.10.248 non-extended behavior.
        return False

    if not check_only:
        updated = text.replace(UPSTREAM_BLOCK, desired, 1)
        sys_c.write_bytes(updated.encode("utf-8"))
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Configure targeted newuname spoof in kernel/sys.c.")
    parser.add_argument("kernel_dir", type=pathlib.Path, help="Path to checked-out kernel source")
    parser.add_argument("--mode", required=True, choices=VALID_UNAME_MODES)
    parser.add_argument("--extended", action="store_true", help="Also spoof uname for init and apexd")
    parser.add_argument("--check", action="store_true", help="Validate anchor without modifying files")
    args = parser.parse_args(argv)

    changed = patch_uname_spoof(
        args.kernel_dir,
        mode=args.mode,
        extended=args.extended,
        check_only=args.check,
    )
    action = "would update" if args.check else ("updated" if changed else "unchanged (already matches)")
    print(f"OK: uname_spoof={args.mode} extended={args.extended} ({action}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
