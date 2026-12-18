import pathlib
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def parse_env_file(path: pathlib.Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise AssertionError(f"Malformed env line in {path}: {raw_line!r}")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key.strip()] = value
    return values


class TestRepoFoundation(unittest.TestCase):
    def test_upstream_env_pins_exact_commits(self) -> None:
        env_path = REPO_ROOT / "config" / "upstream.env"
        self.assertTrue(env_path.is_file(), f"Missing {env_path}")
        env = parse_env_file(env_path)
        self.assertEqual(env.get("TARGET_DEVICE"), "psyche")
        self.assertEqual(
            env.get("UPSTREAM_KERNEL_REPO"),
            "https://github.com/fuxue-linkong/kernel_xiaomi_sm8250_mod.git",
        )
        self.assertEqual(env.get("UPSTREAM_KERNEL_BRANCH"), "backport-5.10-bpf")
        self.assertEqual(
            env.get("UPSTREAM_KERNEL_SHA"),
            "5bb39e9be3f3bbf6b78996ba3671938c2ea72ef9",
        )
        self.assertEqual(
            env.get("ANYKERNEL_REPO"),
            "https://github.com/liyafe1997/AnyKernel3.git",
        )
        self.assertEqual(env.get("ANYKERNEL_BRANCH"), "kona")
        self.assertEqual(
            env.get("ANYKERNEL_SHA"),
            "1ae369a5004c1a577e9d1aa68f49d0c4f8627fc6",
        )
        self.assertEqual(
            env.get("BAKASU_SETUP_URL"),
            "https://raw.githubusercontent.com/Baka-SU/BakaSU/99ff0a27ca5477180da6d70e7387b91b0a9aa5b7/kernel/setup.sh",
        )
        self.assertEqual(
            env.get("BAKASU_COMMIT"),
            "99ff0a27ca5477180da6d70e7387b91b0a9aa5b7",
        )

    def test_gitattributes_enforces_lf(self) -> None:
        attr_path = REPO_ROOT / ".gitattributes"
        self.assertTrue(attr_path.is_file(), f"Missing {attr_path}")
        content = attr_path.read_text(encoding="utf-8")
        for ext in ("*.sh", "*.py", "*.fragment", "*.patch", "*.env", "*.yml", "*.yaml"):
            matching = [
                line for line in content.splitlines()
                if line.strip().startswith(ext) and "eol=lf" in line
            ]
            self.assertTrue(
                matching,
                f".gitattributes must enforce eol=lf for {ext}",
            )

    def test_no_crlf_in_repo_files(self) -> None:
        crlf_files: list[str] = []
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(REPO_ROOT).parts
            if any(part in (".git", "__pycache__", "work", "dist", "out") for part in rel_parts):
                continue
            data = path.read_bytes()
            if b"\r\n" in data:
                crlf_files.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(crlf_files, [], f"CRLF found in files: {crlf_files}")

    def test_specs_and_always_patch_dir_present(self) -> None:
        required = [
            REPO_ROOT / ".gitignore",
            REPO_ROOT / "patches" / "always" / "README.md",
            REPO_ROOT / "docs" / "superpowers" / "specs" / "2026-12-18-mi12x-oneui9-kernel-design.md",
            REPO_ROOT / "docs" / "superpowers" / "plans" / "2026-12-18-mi12x-oneui9-kernel.md",
        ]
        for path in required:
            self.assertTrue(path.is_file(), f"Missing required file: {path}")


if __name__ == "__main__":
    unittest.main()
