import pathlib
import sys
import tempfile
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


BASE_VALID_CONFIG_LINES = [
    'CONFIG_LOCALVERSION="-psyche-oneui9"',
    "# CONFIG_LOCALVERSION_AUTO is not set",
    'CONFIG_CMDLINE="ramoops_memreserve=4M"',
    "CONFIG_CMDLINE_EXTEND=y",
    "CONFIG_BOARD_XIAOMI=y",
    "CONFIG_MACH_XIAOMI_PSYCHE=y",
    "CONFIG_TECHPACK_CAMERA_XIAOMI_PSYCHE=y",
    "CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=y",
    "CONFIG_EROFS_FS=y",
    "CONFIG_EROFS_FS_XATTR=y",
    "CONFIG_EROFS_FS_POSIX_ACL=y",
    "CONFIG_EROFS_FS_SECURITY=y",
    "CONFIG_EROFS_FS_ZIP=y",
    "CONFIG_EROFS_FS_PCPU_KTHREAD=y",
    "CONFIG_F2FS_FS=y",
    "CONFIG_F2FS_FS_SECURITY=y",
    "CONFIG_F2FS_FS_COMPRESSION=y",
    "CONFIG_OVERLAY_FS=y",
    "CONFIG_ANDROID_BINDER_IPC=y",
    "CONFIG_ANDROID_BINDERFS=y",
    "CONFIG_MEMCG=y",
    "CONFIG_MEMCG_SWAP=y",
    "CONFIG_MEMCG_SWAP_ENABLED=y",
    "CONFIG_MEMCG_KMEM=y",
    "CONFIG_BLK_CGROUP=y",
    "CONFIG_CGROUP_SCHED=y",
    "CONFIG_CGROUP_BPF=y",
    "CONFIG_BPF_SYSCALL=y",
    "CONFIG_BPF_LSM=y",
    "CONFIG_BPF_JIT=y",
    "CONFIG_BPF_JIT_ALWAYS_ON=y",
    "CONFIG_NET_CLS_BPF=y",
    "CONFIG_NET_ACT_BPF=y",
    "CONFIG_USERFAULTFD=y",
    "CONFIG_PSI=y",
    "CONFIG_IKCONFIG=y",
    "CONFIG_IKCONFIG_PROC=y",
    "CONFIG_BLK_DEV_LOOP=y",
    "CONFIG_BLK_DEV_LOOP_MIN_COUNT=32",
    "CONFIG_DM_VERITY=y",
    "CONFIG_DM_VERITY_FEC=y",
    "CONFIG_ZRAM=y",
    "CONFIG_ZRAM_DEF_COMP_LZ4=y",
    "CONFIG_ZRAM_WRITEBACK=y",
    "CONFIG_CRYPTO_ZSTD=y",
    "# CONFIG_CRYPTO_LZ4KD is not set",
    "# CONFIG_STATIC_USERMODEHELPER is not set",
    "CONFIG_PSTORE=y",
    "CONFIG_PSTORE_CONSOLE=y",
    "CONFIG_PSTORE_PMSG=y",
    "CONFIG_PSTORE_RAM=y",
    "CONFIG_SECURITY_SELINUX=y",
    "CONFIG_SECURITY_SELINUX_DEVELOP=y",
    "CONFIG_SECURITY_SELINUX_BOOTPARAM=y",
]


def make_resolved_config(
    *,
    variant: str = "miui",
    debug_bringup: bool = True,
    root_solution: str = "none",
    overrides: dict[str, str | None] | None = None,
) -> str:
    entries: dict[str, str] = {}
    for line in BASE_VALID_CONFIG_LINES:
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            sym = line[len("# ") : -len(" is not set")]
            entries[sym] = line
        elif "=" in line:
            sym = line.split("=", 1)[0]
            entries[sym] = line

    if variant == "miui":
        for sym in (
            "CONFIG_XIAOMI_MIUI",
            "CONFIG_SF_BINDER",
            "CONFIG_MILLET",
            "CONFIG_MIUI_ZRAM_MEMORY_TRACKING",
        ):
            entries[sym] = f"{sym}=y"
        entries["CONFIG_MI_MEMORY_SYSFS"] = "# CONFIG_MI_MEMORY_SYSFS is not set"
    else:
        entries["CONFIG_XIAOMI_MIUI"] = "# CONFIG_XIAOMI_MIUI is not set"
        entries["CONFIG_REKERNEL"] = "# CONFIG_REKERNEL is not set"

    if debug_bringup:
        entries["CONFIG_DEBUG_FS"] = "CONFIG_DEBUG_FS=y"
        entries["CONFIG_ZRAM_MEMORY_TRACKING"] = "CONFIG_ZRAM_MEMORY_TRACKING=y"
        entries["CONFIG_PRINTK_TIME"] = "CONFIG_PRINTK_TIME=y"
    else:
        entries["CONFIG_DEBUG_FS"] = "# CONFIG_DEBUG_FS is not set"
        entries["CONFIG_ZRAM_MEMORY_TRACKING"] = "# CONFIG_ZRAM_MEMORY_TRACKING is not set"

    if root_solution == "bakasu-susfs":
        entries["CONFIG_KSU"] = "CONFIG_KSU=y"
        entries["CONFIG_KSU_SUSFS"] = "CONFIG_KSU_SUSFS=y"
        entries["CONFIG_KSU_MANUAL_HOOK"] = "# CONFIG_KSU_MANUAL_HOOK is not set"
        entries["CONFIG_KSU_TRACEPOINT_HOOK"] = "# CONFIG_KSU_TRACEPOINT_HOOK is not set"
    else:
        entries["CONFIG_KSU"] = "# CONFIG_KSU is not set"

    if overrides:
        for sym, line in overrides.items():
            if line is None:
                entries.pop(sym, None)
            else:
                entries[sym] = line

    return "\n".join(entries.values()) + "\n"


class TestKconfigPipeline(unittest.TestCase):
    def test_fragments_parse_cleanly(self) -> None:
        from apply_fragment import parse_fragment_line

        configs_dir = REPO_ROOT / "configs"
        oneui_path = configs_dir / "oneui9_compat.fragment"
        miui_path = configs_dir / "miui_vendor.fragment"
        debug_path = configs_dir / "debug_bringup.fragment"

        parsed: dict[str, dict[str, tuple[str, str | None]]] = {}
        for name, path in (
            ("oneui", oneui_path),
            ("miui", miui_path),
            ("debug", debug_path),
        ):
            self.assertTrue(path.is_file(), f"Missing fragment: {path}")
            entries: dict[str, tuple[str, str | None]] = {}
            for line in path.read_text(encoding="utf-8").splitlines():
                res = parse_fragment_line(line)
                if res is not None:
                    action, sym, val = res
                    entries[sym] = (action, val)
            parsed[name] = entries

        # oneui9_compat.fragment invariants
        self.assertEqual(parsed["oneui"].get("CMDLINE"), ("set-str", "ramoops_memreserve=4M"))
        self.assertEqual(parsed["oneui"].get("STATIC_USERMODEHELPER"), ("disable", None))
        self.assertEqual(parsed["oneui"].get("CRYPTO_LZ4KD"), ("disable", None))
        self.assertEqual(parsed["oneui"].get("ZRAM_DEF_COMP_LZ4"), ("enable", None))
        self.assertEqual(parsed["oneui"].get("ZRAM_WRITEBACK"), ("enable", None))
        self.assertEqual(parsed["oneui"].get("EROFS_FS_ZIP"), ("enable", None))
        self.assertEqual(parsed["oneui"].get("BLK_DEV_LOOP_MIN_COUNT"), ("set-val", "32"))
        self.assertEqual(parsed["oneui"].get("USERFAULTFD"), ("enable", None))
        self.assertEqual(parsed["oneui"].get("BPF_LSM"), ("enable", None))
        self.assertNotIn("ZRAM_MEMORY_TRACKING", parsed["oneui"])
        self.assertNotIn("DEBUG_FS", parsed["oneui"])

        # miui_vendor.fragment invariants
        self.assertEqual(parsed["miui"].get("XIAOMI_MIUI"), ("enable", None))
        self.assertEqual(parsed["miui"].get("SF_BINDER"), ("enable", None))
        self.assertEqual(parsed["miui"].get("MILLET"), ("enable", None))
        self.assertEqual(parsed["miui"].get("MIUI_ZRAM_MEMORY_TRACKING"), ("enable", None))
        self.assertEqual(parsed["miui"].get("MI_MEMORY_SYSFS"), ("disable", None))
        self.assertNotIn("/system/bin/micd", miui_path.read_text(encoding="utf-8"))

        # debug_bringup.fragment invariants
        self.assertEqual(parsed["debug"].get("DEBUG_FS"), ("enable", None))
        self.assertEqual(parsed["debug"].get("ZRAM_MEMORY_TRACKING"), ("enable", None))
        self.assertEqual(parsed["debug"].get("PSTORE_RAM"), ("enable", None))
        self.assertEqual(parsed["debug"].get("PRINTK_TIME"), ("enable", None))

    def test_apply_fragments_updates_config_and_rejects_bad_line(self) -> None:
        from apply_fragment import apply_fragments, parse_fragment_line

        with self.assertRaises(ValueError):
            parse_fragment_line("INVALID LINE WITHOUT EQUALS")

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = pathlib.Path(tmp) / ".config"
            cfg_path.write_text(
                "\n".join(
                    [
                        'CONFIG_CMDLINE="cgroup_disable=pressure ramoops_memreserve=4M"',
                        "CONFIG_STATIC_USERMODEHELPER=y",
                        'CONFIG_STATIC_USERMODEHELPER_PATH="/system/bin/micd"',
                        "CONFIG_CRYPTO_LZ4KD=y",
                        "CONFIG_ZRAM_DEF_COMP_LZ4KD=y",
                        "CONFIG_BLK_DEV_LOOP_MIN_COUNT=16",
                        "CONFIG_MACH_XIAOMI_PSYCHE=y",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            apply_fragments(
                cfg_path,
                [
                    REPO_ROOT / "configs" / "miui_vendor.fragment",
                    REPO_ROOT / "configs" / "oneui9_compat.fragment",
                    REPO_ROOT / "configs" / "debug_bringup.fragment",
                ],
                scripts_config=None,
            )
            result = cfg_path.read_text(encoding="utf-8")
            self.assertIn('CONFIG_CMDLINE="ramoops_memreserve=4M"', result)
            self.assertNotIn("cgroup_disable=pressure", result)
            self.assertIn("# CONFIG_STATIC_USERMODEHELPER is not set", result)
            self.assertIn("# CONFIG_CRYPTO_LZ4KD is not set", result)
            self.assertIn("CONFIG_ZRAM_DEF_COMP_LZ4=y", result)
            self.assertIn("CONFIG_BLK_DEV_LOOP_MIN_COUNT=32", result)
            self.assertIn("CONFIG_DEBUG_FS=y", result)
            self.assertIn("CONFIG_ZRAM_MEMORY_TRACKING=y", result)

    def test_verify_config_passes_all_valid_combinations(self) -> None:
        from verify_config import verify_kernel_config

        combos = [
            ("miui", True, "none"),
            ("miui", False, "none"),
            ("miui", False, "bakasu-susfs"),
            ("aosp", True, "none"),
            ("aosp", False, "bakasu-susfs"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for variant, debug_bringup, root_solution in combos:
                cfg_path = pathlib.Path(tmp) / f"cfg_{variant}_{debug_bringup}_{root_solution}"
                cfg_path.write_text(
                    make_resolved_config(
                        variant=variant,
                        debug_bringup=debug_bringup,
                        root_solution=root_solution,
                    ),
                    encoding="utf-8",
                )
                failures = verify_kernel_config(cfg_path, variant, debug_bringup, root_solution)
                self.assertEqual(
                    failures,
                    [],
                    f"Unexpected failures for {(variant, debug_bringup, root_solution)}: {failures}",
                )

    def test_verify_config_fails_loudly_on_drops_and_forbidden_values(self) -> None:
        from verify_config import verify_kernel_config

        cases = [
            ("missing psyche board", "miui", True, "none", {"CONFIG_MACH_XIAOMI_PSYCHE": None}),
            ("missing psyche camera", "miui", True, "none", {"CONFIG_TECHPACK_CAMERA_XIAOMI_PSYCHE": None}),
            ("missing EROFS_FS_ZIP", "miui", True, "none", {"CONFIG_EROFS_FS_ZIP": None}),
            ("missing BPF_LSM", "miui", True, "none", {"CONFIG_BPF_LSM": None}),
            ("pressure disabled in cmdline", "miui", True, "none", {"CONFIG_CMDLINE": 'CONFIG_CMDLINE="cgroup_disable=pressure ramoops_memreserve=4M"'}),
            ("missing ramoops in cmdline", "miui", True, "none", {"CONFIG_CMDLINE": 'CONFIG_CMDLINE=""'}),
            ("micd static usermodehelper", "miui", True, "none", {"CONFIG_STATIC_USERMODEHELPER_PATH": 'CONFIG_STATIC_USERMODEHELPER_PATH="/system/bin/micd"'}),
            ("static usermodehelper enabled", "miui", True, "none", {"CONFIG_STATIC_USERMODEHELPER": "CONFIG_STATIC_USERMODEHELPER=y"}),
            ("lz4kd enabled", "miui", True, "none", {"CONFIG_CRYPTO_LZ4KD": "CONFIG_CRYPTO_LZ4KD=y"}),
            ("loop min count too low", "miui", True, "none", {"CONFIG_BLK_DEV_LOOP_MIN_COUNT": "CONFIG_BLK_DEV_LOOP_MIN_COUNT=16"}),
            ("debug true missing zram tracking", "miui", True, "none", {"CONFIG_ZRAM_MEMORY_TRACKING": None}),
            ("debug true missing debugfs", "miui", True, "none", {"CONFIG_DEBUG_FS": "# CONFIG_DEBUG_FS is not set"}),
            ("debug false leaks debugfs", "miui", False, "none", {"CONFIG_DEBUG_FS": "CONFIG_DEBUG_FS=y"}),
            ("miui missing XIAOMI_MIUI", "miui", True, "none", {"CONFIG_XIAOMI_MIUI": "# CONFIG_XIAOMI_MIUI is not set"}),
            ("aosp leaks XIAOMI_MIUI", "aosp", True, "none", {"CONFIG_XIAOMI_MIUI": "CONFIG_XIAOMI_MIUI=y"}),
            ("bakasu missing KSU_SUSFS", "miui", True, "bakasu-susfs", {"CONFIG_KSU_SUSFS": None}),
            ("bakasu conflicting KSU_MANUAL_HOOK", "miui", True, "bakasu-susfs", {"CONFIG_KSU_MANUAL_HOOK": "CONFIG_KSU_MANUAL_HOOK=y"}),
            ("bakasu conflicting KSU_TRACEPOINT_HOOK", "miui", True, "bakasu-susfs", {"CONFIG_KSU_TRACEPOINT_HOOK": "CONFIG_KSU_TRACEPOINT_HOOK=y"}),
            ("root none leaks KSU", "miui", True, "none", {"CONFIG_KSU": "CONFIG_KSU=y"}),
        ]

        with tempfile.TemporaryDirectory() as tmp:
            for label, variant, debug_bringup, root_solution, overrides in cases:
                cfg_path = pathlib.Path(tmp) / "test.config"
                cfg_path.write_text(
                    make_resolved_config(
                        variant=variant,
                        debug_bringup=debug_bringup,
                        root_solution=root_solution,
                        overrides=overrides,
                    ),
                    encoding="utf-8",
                )
                failures = verify_kernel_config(cfg_path, variant, debug_bringup, root_solution)
                self.assertTrue(failures, f"Expected failure for case {label!r}, got none")

    def test_shell_wrappers_exist(self) -> None:
        for rel in ("scripts/configure_kernel.sh", "scripts/verify_config.sh"):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing {rel}")
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("#!/usr/bin/env bash\n"), f"Bad shebang in {rel}")
            self.assertIn("set -euo pipefail", text, f"Missing strict mode in {rel}")

    def test_configure_kernel_enables_susfs_and_disables_conflicting_hooks(self) -> None:
        cfg_sh = (REPO_ROOT / "scripts" / "configure_kernel.sh").read_text(encoding="utf-8")
        self.assertIn("-e KSU_SUSFS", cfg_sh)
        self.assertIn("-d KSU_MANUAL_HOOK", cfg_sh)
        self.assertIn("-d KSU_TRACEPOINT_HOOK", cfg_sh)
        self.assertNotIn("-e KSU_MANUAL_HOOK", cfg_sh)

    def test_no_silent_lto_mismatch(self) -> None:
        miui_frag = (REPO_ROOT / "configs" / "miui_vendor.fragment").read_text(encoding="utf-8")
        cfg_sh = (REPO_ROOT / "scripts" / "configure_kernel.sh").read_text(encoding="utf-8")
        # Upstream MAKE_ARGS uses GNU ld (no LD=ld.lld), so fragments/scripts must not request LTO_CLANG
        self.assertNotIn("CONFIG_LTO_CLANG=y", miui_frag)
        self.assertNotIn("CONFIG_THINLTO=y", miui_frag)
        self.assertNotIn("-e LTO_CLANG", cfg_sh)
        self.assertNotIn("-e THINLTO", cfg_sh)


if __name__ == "__main__":
    unittest.main()
