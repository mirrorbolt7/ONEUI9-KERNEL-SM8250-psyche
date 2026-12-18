#!/usr/bin/env python3
"""Parse and apply Kconfig .fragment files to a Linux kernel .config."""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys


_DISABLE_RE = re.compile(r"^#\s*CONFIG_([A-Za-z0-9_]+)\s+is\s+not\s+set\s*$")
_ASSIGN_RE = re.compile(r"^CONFIG_([A-Za-z0-9_]+)=(.*)$")
_INT_RE = re.compile(r"^-?(?:0x[0-9a-fA-F]+|[0-9]+)$")


def parse_fragment_line(line: str) -> tuple[str, str, str | None] | None:
    """Parse one Kconfig fragment line into (action, symbol_without_CONFIG, value)."""
    stripped = line.strip()
    if not stripped:
        return None

    m_disable = _DISABLE_RE.match(stripped)
    if m_disable:
        return ("disable", m_disable.group(1), None)

    if stripped.startswith("#"):
        return None

    m_assign = _ASSIGN_RE.match(stripped)
    if not m_assign:
        raise ValueError(f"Malformed Kconfig fragment line: {line!r}")

    sym = m_assign.group(1)
    raw_val = m_assign.group(2).strip()
    if raw_val == "y":
        return ("enable", sym, None)
    if raw_val == "m":
        return ("module", sym, None)
    if raw_val == "n":
        return ("disable", sym, None)
    if len(raw_val) >= 2 and raw_val[0] == '"' and raw_val[-1] == '"':
        return ("set-str", sym, raw_val[1:-1])
    if _INT_RE.match(raw_val):
        return ("set-val", sym, raw_val)

    raise ValueError(f"Unsupported Kconfig value in line: {line!r}")


def _to_scripts_config_args(action: str, sym: str, val: str | None) -> list[str]:
    if action == "enable":
        return ["-e", sym]
    if action == "module":
        return ["-m", sym]
    if action == "disable":
        return ["-d", sym]
    if action == "set-str":
        return ["--set-str", sym, val or ""]
    if action == "set-val":
        return ["--set-val", sym, val or "0"]
    raise ValueError(f"Unknown action: {action}")


def _render_config_line(action: str, sym: str, val: str | None) -> str:
    full = f"CONFIG_{sym}"
    if action == "enable":
        return f"{full}=y"
    if action == "module":
        return f"{full}=m"
    if action == "disable":
        return f"# {full} is not set"
    if action == "set-str":
        return f'{full}="{val or ""}"'
    if action == "set-val":
        return f"{full}={val}"
    raise ValueError(f"Unknown action: {action}")


def _apply_direct(config_path: pathlib.Path, ops: list[tuple[str, str, str | None]]) -> None:
    lines = config_path.read_text(encoding="utf-8").splitlines() if config_path.exists() else []
    for action, sym, val in ops:
        full = f"CONFIG_{sym}"
        rendered = _render_config_line(action, sym, val)
        new_lines: list[str] = []
        replaced = False
        for line in lines:
            if line.startswith(f"{full}=") or line.strip() == f"# {full} is not set":
                if not replaced:
                    new_lines.append(rendered)
                    replaced = True
            else:
                new_lines.append(line)
        if not replaced:
            new_lines.append(rendered)
        lines = new_lines
    config_path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def apply_fragments(
    config_path: pathlib.Path,
    fragment_paths: list[pathlib.Path],
    scripts_config: pathlib.Path | None = None,
) -> list[list[str]]:
    """Apply Kconfig fragment files to config_path and return scripts/config commands."""
    ops: list[tuple[str, str, str | None]] = []
    for frag in fragment_paths:
        for lineno, raw in enumerate(frag.read_text(encoding="utf-8").splitlines(), start=1):
            try:
                parsed = parse_fragment_line(raw)
            except ValueError as exc:
                raise ValueError(f"{frag}:{lineno}: {exc}") from exc
            if parsed is not None:
                ops.append(parsed)

    commands: list[list[str]] = []
    if scripts_config is not None:
        base_cmd = [str(scripts_config), "--file", str(config_path)]
        for action, sym, val in ops:
            cmd = base_cmd + _to_scripts_config_args(action, sym, val)
            commands.append(cmd)
            subprocess.run(cmd, check=True)
    else:
        for action, sym, val in ops:
            commands.append(["scripts/config", "--file", str(config_path)] + _to_scripts_config_args(action, sym, val))
        _apply_direct(config_path, ops)

    return commands


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply Kconfig fragment files to a kernel .config.")
    parser.add_argument("--config", required=True, type=pathlib.Path, help="Path to out/.config")
    parser.add_argument(
        "--scripts-config",
        type=pathlib.Path,
        default=None,
        help="Path to kernel scripts/config executable (if omitted, edits .config directly)",
    )
    parser.add_argument("fragments", nargs="+", type=pathlib.Path, help="Fragment files in application order")
    args = parser.parse_args(argv)

    apply_fragments(args.config, args.fragments, scripts_config=args.scripts_config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
