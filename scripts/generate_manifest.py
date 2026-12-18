#!/usr/bin/env python3
"""Generate build-manifest.json and SHA256SUMS for raw-boot-assets."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import sys


EXCLUDED_FILES = {"build-manifest.json", "SHA256SUMS"}


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(
    assets_dir: pathlib.Path,
    metadata: dict[str, str],
    applied_patches: list[str],
) -> dict:
    """Build structured build manifest dictionary for assets_dir."""
    file_entries: list[dict[str, object]] = []
    all_files = sorted(
        (p for p in assets_dir.rglob("*") if p.is_file()),
        key=lambda p: p.relative_to(assets_dir).as_posix(),
    )
    for path in all_files:
        rel = path.relative_to(assets_dir).as_posix()
        if rel in EXCLUDED_FILES:
            continue
        file_entries.append(
            {
                "path": rel,
                "size_bytes": path.stat().st_size,
                "sha256": _sha256_file(path),
            }
        )

    return {
        "device": metadata.get("device", "psyche"),
        "build_timestamp_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "upstream": {
            "repo": metadata.get("upstream_repo", ""),
            "sha": metadata.get("upstream_sha", ""),
        },
        "options": {
            "variant": metadata.get("variant", "miui"),
            "selinux_mode": metadata.get("selinux_mode", "permissive"),
            "uname_spoof": metadata.get("uname_spoof", "5.10.248"),
            "uname_spoof_extended": metadata.get("uname_spoof_extended", "false"),
            "root_solution": metadata.get("root_solution", "none"),
            "debug_bringup": metadata.get("debug_bringup", "true"),
        },
        "compiler": metadata.get("compiler", ""),
        "anykernel_zip": metadata.get("zip_filename", ""),
        "applied_patches": applied_patches,
        "files": file_entries,
    }


def write_manifest_and_checksums(
    assets_dir: pathlib.Path, manifest: dict
) -> tuple[pathlib.Path, pathlib.Path]:
    """Write build-manifest.json and SHA256SUMS (LF endings) into assets_dir."""
    manifest_path = assets_dir / "build-manifest.json"
    sums_path = assets_dir / "SHA256SUMS"

    manifest_text = json.dumps(manifest, indent=2, sort_keys=False) + "\n"
    manifest_path.write_bytes(manifest_text.encode("utf-8"))

    sums_lines = [f"{entry['sha256']}  {entry['path']}" for entry in manifest["files"]]
    sums_path.write_bytes(("\n".join(sums_lines) + "\n").encode("utf-8"))

    return manifest_path, sums_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Phase-2 raw-boot-assets manifest and checksums.")
    parser.add_argument("--assets-dir", required=True, type=pathlib.Path)
    parser.add_argument("--metadata-json", required=True, type=str)
    parser.add_argument("--patches-file", type=pathlib.Path, default=None)
    args = parser.parse_args(argv)

    metadata = json.loads(args.metadata_json)
    patches: list[str] = []
    if args.patches_file is not None and args.patches_file.is_file():
        patches = [
            line.strip()
            for line in args.patches_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    manifest = build_manifest(args.assets_dir, metadata=metadata, applied_patches=patches)
    manifest_path, sums_path = write_manifest_and_checksums(args.assets_dir, manifest)
    print(f"OK: Wrote {manifest_path} and {sums_path} ({len(manifest['files'])} files).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
