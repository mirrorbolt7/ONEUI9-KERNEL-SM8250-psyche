import hashlib
import json
import pathlib
import sys
import tempfile
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def uncommented_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    return lines


class TestPackagingAndAnyKernel(unittest.TestCase):
    def test_anykernel_script_is_boot_header_v3_safe(self) -> None:
        ak_path = REPO_ROOT / "anykernel" / "anykernel.sh"
        self.assertTrue(ak_path.is_file(), f"Missing {ak_path}")
        text = ak_path.read_text(encoding="utf-8")
        active = "\n".join(uncommented_lines(text))

        self.assertIn("do.devicecheck=1", text)
        self.assertIn("device.name1=psyche", text)
        self.assertIn("device.name2=psyche_global", text)
        self.assertIn("device.name3=psyche_in", text)
        self.assertIn("block=boot;", active)
        self.assertIn("is_slot_device=auto;", active)
        self.assertIn("patch_vbmeta_flag=auto;", active)
        self.assertIn("split_boot;", active)
        self.assertIn("flash_boot;", active)

        # Strictly forbidden on psyche Boot Header v3 AnyKernel3 flasher
        self.assertNotIn("vendor_boot", active)
        self.assertNotIn("flash_dtbo", active)
        self.assertNotIn("dtbo", active)
        self.assertNotIn("/dtb", active)

    def test_package_script_never_puts_dtb_or_dtbo_in_anykernel_zip(self) -> None:
        pkg_path = REPO_ROOT / "scripts" / "package_artifacts.sh"
        self.assertTrue(pkg_path.is_file(), f"Missing {pkg_path}")
        text = pkg_path.read_text(encoding="utf-8")
        active_lines = uncommented_lines(text)
        active = "\n".join(active_lines)

        # Must stage Image into AnyKernel3 and strip any stray dtb/dtbo before zipping
        self.assertIn("Image", active)
        self.assertIn("raw-boot-assets", active)
        self.assertIn("reference-do-not-flash", active)

        # No line may copy dtb or dtbo into the AnyKernel staging folder
        for line in active_lines:
            if "ak_stage" in line.lower() or "anykernel" in line.lower():
                if line.startswith(("cp ", "mv ")):
                    self.assertNotIn("dtb", line, f"AnyKernel staging must never copy dtb/dtbo: {line}")

    def test_generate_manifest_and_checksums(self) -> None:
        from generate_manifest import build_manifest, write_manifest_and_checksums

        with tempfile.TemporaryDirectory() as tmp:
            assets_dir = pathlib.Path(tmp) / "raw-boot-assets"
            ref_dir = assets_dir / "reference-do-not-flash"
            ref_dir.mkdir(parents=True)

            sample_files = {
                "Image": b"KERNEL_IMAGE_BYTES",
                "Image.gz": b"GZIPPED_KERNEL_BYTES",
                "dtb": b"CONCATENATED_DTB_BYTES",
                "kernel.config": b"CONFIG_MACH_XIAOMI_PSYCHE=y\n",
                "savedefconfig": b"CONFIG_MACH_XIAOMI_PSYCHE=y\n",
                "reference-do-not-flash/dtbo.img": b"REFERENCE_DTBO_BYTES",
            }
            for rel, payload in sample_files.items():
                (assets_dir / rel).write_bytes(payload)

            metadata = {
                "device": "psyche",
                "variant": "miui",
                "selinux_mode": "permissive",
                "uname_spoof": "5.10.248",
                "uname_spoof_extended": "false",
                "root_solution": "none",
                "debug_bringup": "true",
                "upstream_repo": "https://github.com/fuxue-linkong/kernel_xiaomi_sm8250_mod.git",
                "upstream_sha": "5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9",
                "compiler": "Ubuntu clang version 18.1.3",
                "zip_filename": "AnyKernel3_psyche_oneui9_miui_permissive_none_5.10.248_20261218_5bb39e9b.zip",
            }
            patches = [
                "optional/apply_selinux_permissive.py (selinux_mode=permissive)",
                "optional/apply_uname_spoof.py (mode=5.10.248, extended=false)",
            ]

            manifest = build_manifest(assets_dir, metadata=metadata, applied_patches=patches)
            manifest_path, sums_path = write_manifest_and_checksums(assets_dir, manifest)

            self.assertTrue(manifest_path.is_file())
            self.assertTrue(sums_path.is_file())

            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["device"], "psyche")
            self.assertEqual(loaded["upstream"]["sha"], "5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9")
            self.assertEqual(loaded["options"]["variant"], "miui")
            self.assertEqual(loaded["options"]["selinux_mode"], "permissive")
            self.assertEqual(loaded["applied_patches"], patches)

            by_path = {entry["path"]: entry for entry in loaded["files"]}
            self.assertEqual(set(by_path.keys()), set(sample_files.keys()))
            for rel, payload in sample_files.items():
                expected_sha = hashlib.sha256(payload).hexdigest()
                self.assertEqual(by_path[rel]["sha256"], expected_sha)
                self.assertEqual(by_path[rel]["size_bytes"], len(payload))

            sums_lines = sums_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(sums_lines), len(sample_files))
            for rel, payload in sample_files.items():
                expected_line = f"{hashlib.sha256(payload).hexdigest()}  {rel}"
                self.assertIn(expected_line, sums_lines)

            # Re-running excludes build-manifest.json and SHA256SUMS from self-hashing
            manifest2 = build_manifest(assets_dir, metadata=metadata, applied_patches=patches)
            paths2 = {entry["path"] for entry in manifest2["files"]}
            self.assertEqual(paths2, set(sample_files.keys()))

    def test_build_and_package_scripts_exist(self) -> None:
        for rel in ("scripts/package_artifacts.sh", "scripts/build.sh"):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing {rel}")
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("#!/usr/bin/env bash\n"), f"Bad shebang in {rel}")
            self.assertIn("set -euo pipefail", text, f"Missing strict mode in {rel}")

    def test_build_sh_builds_reference_dtbo_img(self) -> None:
        build_sh = (REPO_ROOT / "scripts" / "build.sh").read_text(encoding="utf-8")
        self.assertIn("Image Image.gz dtbs dtbo.img", build_sh)


if __name__ == "__main__":
    unittest.main()
