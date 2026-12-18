import pathlib
import py_compile
import re
import unittest

import yaml


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestWorkflowAndRepo(unittest.TestCase):
    def _load_workflow(self) -> dict:
        wf_path = REPO_ROOT / ".github" / "workflows" / "build-kernel.yml"
        self.assertTrue(wf_path.is_file(), f"Missing workflow file: {wf_path}")
        data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        return data

    def test_workflow_yaml_parses_and_matches_spec_inputs(self) -> None:
        wf = self._load_workflow()
        triggers = wf.get("on", wf.get(True))
        self.assertIsInstance(triggers, dict)
        self.assertIn("workflow_dispatch", triggers)
        self.assertIn("push", triggers)
        self.assertIn("v*", triggers["push"].get("tags", []))

        inputs = triggers["workflow_dispatch"]["inputs"]
        self.assertEqual(inputs["variant"]["default"], "miui")
        self.assertEqual(inputs["variant"]["options"], ["miui", "aosp"])
        self.assertEqual(inputs["selinux_mode"]["default"], "permissive")
        self.assertEqual(inputs["selinux_mode"]["options"], ["permissive", "enforcing"])
        self.assertEqual(inputs["uname_spoof"]["default"], "5.10.248")
        self.assertEqual(
            inputs["uname_spoof"]["options"],
            ["5.10.248", "5.15.178", "6.6.80", "off"],
        )
        self.assertEqual(inputs["uname_spoof_extended"]["default"], False)
        self.assertEqual(inputs["root_solution"]["default"], "none")
        self.assertEqual(inputs["root_solution"]["options"], ["none", "bakasu-susfs"])
        self.assertEqual(inputs["debug_bringup"]["default"], True)
        self.assertIn("upstream_repo", inputs)
        self.assertIn("upstream_ref", inputs)
        self.assertEqual(inputs["publish_release"]["default"], False)

        jobs = wf["jobs"]
        self.assertIn("validate", jobs)
        self.assertIn("build", jobs)
        self.assertEqual(jobs["build"]["runs-on"], "ubuntu-24.04")
        self.assertEqual(jobs["build"]["needs"], "validate")

        upload_steps = [
            step for step in jobs["build"]["steps"]
            if str(step.get("uses", "")).startswith("actions/upload-artifact@")
        ]
        self.assertGreaterEqual(
            len(upload_steps),
            2,
            "Build job must upload AnyKernel3 ZIP and raw-boot-assets as two separate artifacts",
        )
        upload_paths = [str(step.get("with", {}).get("path", "")) for step in upload_steps]
        self.assertTrue(any(".zip" in p for p in upload_paths), f"Missing ZIP artifact upload: {upload_paths}")
        self.assertTrue(
            any("raw-boot-assets" in p for p in upload_paths),
            f"Missing raw-boot-assets artifact upload: {upload_paths}",
        )

    def test_workflow_never_interpolates_inputs_in_run_blocks(self) -> None:
        wf = self._load_workflow()
        for job_name, job in wf["jobs"].items():
            for idx, step in enumerate(job.get("steps", [])):
                run_block = step.get("run", "")
                if not run_block:
                    continue
                self.assertNotIn(
                    "${{ inputs.",
                    run_block,
                    f"Shell injection risk in {job_name} step #{idx}: pass inputs via env:",
                )
                self.assertNotIn(
                    "${{ github.event.inputs.",
                    run_block,
                    f"Shell injection risk in {job_name} step #{idx}: pass inputs via env:",
                )

    def test_all_referenced_scripts_and_files_exist(self) -> None:
        wf_text = (REPO_ROOT / ".github" / "workflows" / "build-kernel.yml").read_text(encoding="utf-8")
        referenced = sorted(set(re.findall(r"scripts/[A-Za-z0-9_.-]+", wf_text)))
        self.assertTrue(referenced, "Workflow should invoke scripts/ helpers")
        for rel in referenced:
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Workflow references missing file: {rel}")

        # Compile every Python file cleanly
        for py_file in REPO_ROOT.rglob("*.py"):
            if "__pycache__" in py_file.parts:
                continue
            py_compile.compile(str(py_file), doraise=True)

        # Verify every scripts/*.sh has bash shebang + strict mode
        for sh_file in (REPO_ROOT / "scripts").glob("*.sh"):
            text = sh_file.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("#!/usr/bin/env bash\n"), f"Bad shebang: {sh_file}")
            self.assertIn("set -euo pipefail", text, f"Missing strict mode: {sh_file}")

        # Repo-wide CRLF check
        crlf_files = []
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file():
                continue
            if any(part in (".git", "__pycache__", "work", "dist", "out") for part in path.relative_to(REPO_ROOT).parts):
                continue
            if b"\r\n" in path.read_bytes():
                crlf_files.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(crlf_files, [], f"CRLF detected in: {crlf_files}")

    def test_readme_covers_required_sections(self) -> None:
        readme_path = REPO_ROOT / "README.md"
        self.assertTrue(readme_path.is_file(), f"Missing {readme_path}")
        text = readme_path.read_text(encoding="utf-8")
        for needle in (
            "psyche",
            "One UI 9",
            "vendor_boot",
            "dtbo",
            "console-ramoops-0",
            "raw-boot-assets",
            "patches/always",
            "Actions",
        ):
            self.assertIn(needle, text, f"README.md missing required topic: {needle}")

    def test_release_step_handles_tags_target_and_reruns(self) -> None:
        wf = self._load_workflow()
        release_steps = [
            step for step in wf["jobs"]["build"]["steps"]
            if "Publish GitHub Release" in step.get("name", "")
        ]
        self.assertEqual(len(release_steps), 1)
        step = release_steps[0]
        cond = step.get("if", "")
        self.assertIn("github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')", cond)
        self.assertIn("GITHUB_SHA", step.get("env", {}))
        run_script = step.get("run", "")
        self.assertIn('--target "${GITHUB_SHA}"', run_script)
        self.assertIn("gh release view", run_script)
        self.assertIn("--clobber", run_script)


if __name__ == "__main__":
    unittest.main()
