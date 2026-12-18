import pathlib
import sys
import tempfile
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OPT_PATCH_DIR = REPO_ROOT / "patches" / "optional"
if str(OPT_PATCH_DIR) not in sys.path:
    sys.path.insert(0, str(OPT_PATCH_DIR))


UPSTREAM_HOOKS_C = """\
#ifdef CONFIG_SECURITY_SELINUX_DEVELOP
static int selinux_enforcing_boot __initdata;

static int __init enforcing_setup(char *str)
{
\tunsigned long enforcing;
\tif (!kstrtoul(str, 0, &enforcing))
\t\tselinux_enforcing_boot = enforcing ? 1 : 0;
\treturn 1;
}
__setup("enforcing=", enforcing_setup);
#else
#define selinux_enforcing_boot 1
#endif
"""

UPSTREAM_SELINUXFS_C = """\
static ssize_t sel_write_enforce(struct file *file, const char __user *buf,
\t\t\t\t size_t count, loff_t *ppos)

{
\tstruct selinux_fs_info *fsi = file_inode(file)->i_sb->s_fs_info;
\tstruct selinux_state *state = fsi->state;
\tchar *page = NULL;
\tssize_t length;
\tint old_value, new_value;

\tlength = -EINVAL;
\tif (sscanf(page, "%d", &new_value) != 1)
\t\tgoto out;

\tnew_value = !!new_value;

\told_value = enforcing_enabled(state);
\tif (new_value != old_value) {
\t\tenforcing_set(state, new_value);
\t}
\tlength = count;
out:
\tkfree(page);
\treturn length;
}
"""

UPSTREAM_SYS_C = """\
SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name)
{
\tstruct new_utsname tmp;

\tdown_read(&uts_sem);
\tmemcpy(&tmp, utsname(), sizeof(tmp));
#ifdef CONFIG_KSU_SUSFS_SPOOF_UNAME
\tif (static_branch_likely(&susfs_is_uname_spoof_buffer_set))
\t\tsusfs_spoof_uname(&tmp);
#endif
\tif (!strncmp(current->comm, "bpfloader", 9) ||
\t    !strncmp(current->comm, "netbpfload", 10) ||
\t    !strncmp(current->comm, "netd", 4) ||
\t    !strncmp(current->comm, "uprobestats", 11)) {
\t\tstrcpy(tmp.release, "5.10.248");
\t\tpr_debug("fake uname: %s release=%s\\n",
\t\t\t current->comm, tmp.release);
\t}
\tup_read(&uts_sem);
\tif (copy_to_user(name, &tmp, sizeof(tmp)))
\t\treturn -EFAULT;
\treturn 0;
}
"""


def write_mock_kernel_tree(root: pathlib.Path) -> None:
    (root / "security" / "selinux").mkdir(parents=True, exist_ok=True)
    (root / "kernel").mkdir(parents=True, exist_ok=True)
    (root / "security" / "selinux" / "hooks.c").write_bytes(UPSTREAM_HOOKS_C.encode("utf-8"))
    (root / "security" / "selinux" / "selinuxfs.c").write_bytes(UPSTREAM_SELINUXFS_C.encode("utf-8"))
    (root / "kernel" / "sys.c").write_bytes(UPSTREAM_SYS_C.encode("utf-8"))


class TestKernelPatchers(unittest.TestCase):
    def test_selinux_permissive_patches_hooks_and_selinuxfs(self) -> None:
        from apply_selinux_permissive import patch_selinux_permissive

        with tempfile.TemporaryDirectory() as tmp:
            kdir = pathlib.Path(tmp)
            write_mock_kernel_tree(kdir)

            # Check-only does not mutate files
            would_change = patch_selinux_permissive(kdir, check_only=True)
            self.assertTrue(would_change)
            self.assertEqual(
                (kdir / "security" / "selinux" / "hooks.c").read_text(encoding="utf-8"),
                UPSTREAM_HOOKS_C,
            )

            # Apply patch
            changed = patch_selinux_permissive(kdir, check_only=False)
            self.assertTrue(changed)

            hooks = (kdir / "security" / "selinux" / "hooks.c").read_text(encoding="utf-8")
            selinuxfs = (kdir / "security" / "selinux" / "selinuxfs.c").read_text(encoding="utf-8")

            self.assertIn("selinux_enforcing_boot = 0;", hooks)
            self.assertNotIn("selinux_enforcing_boot = enforcing ? 1 : 0;", hooks)
            self.assertIn("new_value = 0;", selinuxfs)
            self.assertNotIn("new_value = !!new_value;", selinuxfs)

            # Idempotent re-run
            changed_again = patch_selinux_permissive(kdir, check_only=False)
            self.assertFalse(changed_again)
            self.assertEqual(
                (kdir / "security" / "selinux" / "selinuxfs.c").read_text(encoding="utf-8"),
                selinuxfs,
            )

    def test_selinux_permissive_fails_loudly_on_drifted_anchor(self) -> None:
        from apply_selinux_permissive import patch_selinux_permissive

        with tempfile.TemporaryDirectory() as tmp:
            kdir = pathlib.Path(tmp)
            write_mock_kernel_tree(kdir)
            (kdir / "security" / "selinux" / "selinuxfs.c").write_text(
                "/* completely unrelated selinuxfs */\n",
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError):
                patch_selinux_permissive(kdir, check_only=False)

    def test_uname_spoof_all_modes_and_extended(self) -> None:
        from apply_uname_spoof import patch_uname_spoof

        with tempfile.TemporaryDirectory() as tmp:
            kdir = pathlib.Path(tmp)
            write_mock_kernel_tree(kdir)
            sys_c = kdir / "kernel" / "sys.c"

            # Upstream default 5.10.248 without extended validates anchor and keeps 5.10.248
            patch_uname_spoof(kdir, mode="5.10.248", extended=False)
            text = sys_c.read_text(encoding="utf-8")
            self.assertIn('strcpy(tmp.release, "5.10.248");', text)
            self.assertNotIn('"init"', text)
            self.assertNotIn('"apexd"', text)

            # Switch to 5.15.178
            changed = patch_uname_spoof(kdir, mode="5.15.178", extended=False)
            self.assertTrue(changed)
            text = sys_c.read_text(encoding="utf-8")
            self.assertIn('strcpy(tmp.release, "5.15.178");', text)
            self.assertNotIn('"5.10.248"', text)

            # Idempotent re-run of same mode
            self.assertFalse(patch_uname_spoof(kdir, mode="5.15.178", extended=False))

            # Switch to 6.6.80 + extended (adds init and apexd)
            changed = patch_uname_spoof(kdir, mode="6.6.80", extended=True)
            self.assertTrue(changed)
            text = sys_c.read_text(encoding="utf-8")
            self.assertIn('strcpy(tmp.release, "6.6.80");', text)
            self.assertIn('!strncmp(current->comm, "init", 4)', text)
            self.assertIn('!strncmp(current->comm, "apexd", 5)', text)

            # Switch to off
            changed = patch_uname_spoof(kdir, mode="off", extended=False)
            self.assertTrue(changed)
            text = sys_c.read_text(encoding="utf-8")
            self.assertIn("#if 0", text)
            self.assertFalse(patch_uname_spoof(kdir, mode="off", extended=False))

    def test_uname_spoof_fails_on_invalid_mode_or_drifted_anchor(self) -> None:
        from apply_uname_spoof import patch_uname_spoof

        with tempfile.TemporaryDirectory() as tmp:
            kdir = pathlib.Path(tmp)
            write_mock_kernel_tree(kdir)
            with self.assertRaises(ValueError):
                patch_uname_spoof(kdir, mode="9.9.9", extended=False)

            (kdir / "kernel" / "sys.c").write_text(
                "SYSCALL_DEFINE1(newuname, struct new_utsname __user *, name) { return 0; }\n",
                encoding="utf-8",
            )
            with self.assertRaises(RuntimeError):
                patch_uname_spoof(kdir, mode="5.15.178", extended=False)

    def test_prep_scripts_exist_with_strict_bash(self) -> None:
        for rel in (
            "scripts/setup_toolchain.sh",
            "scripts/fetch_sources.sh",
            "scripts/apply_patches.sh",
            "scripts/apply_miui_dts.sh",
        ):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing {rel}")
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("#!/usr/bin/env bash\n"), f"Bad shebang in {rel}")
            self.assertIn("set -euo pipefail", text, f"Missing strict mode in {rel}")

    def test_apply_patches_verifies_bakasu_commit_head(self) -> None:
        script = (REPO_ROOT / "scripts" / "apply_patches.sh").read_text(encoding="utf-8")
        self.assertIn('git -C "${KERNEL_DIR}/KernelSU" rev-parse HEAD', script)
        self.assertIn("${BAKASU_COMMIT}", script)


if __name__ == "__main__":
    unittest.main()
