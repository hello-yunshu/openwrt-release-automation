import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from openwrt_release_automation import config as config_mod
from openwrt_release_automation import runner
from openwrt_release_automation import versions
from openwrt_release_automation.adapters import targets_registry
import render_openwrt_targets


class VersionsTests(unittest.TestCase):
    def test_stable_versions_filters_prereleases_and_dedupes(self):
        index = {"stable_version": "25.12.8", "oldstable_version": "24.10.9-rc1"}
        self.assertEqual(versions.stable_versions(index), ["25.12.8"])
        self.assertEqual(versions.series("25.12.8"), "25.12")
        self.assertEqual(versions.version_key("25.12.8"), (25, 12, 8))

    def test_stable_versions_requires_a_valid_version(self):
        with self.assertRaises(ValueError):
            versions.stable_versions({"stable_version": "bad"})


class ConfigTests(unittest.TestCase):
    def test_defaults_and_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / ".github/openwrt-release-watch.json").write_text(
                json.dumps({"adapter": "scripts/watch_openwrt_releases.py",
                            "commitSubject": "chore(release): qualify OpenWrt {versions}"}))
            cfg = config_mod.load_config(root)
            self.assertEqual(cfg["adapter"], "scripts/watch_openwrt_releases.py")
            self.assertEqual(cfg["waitAttempts"], 330)
            self.assertEqual(
                config_mod.render_key(cfg, "commitSubject", {"versions": "25.12.8"}),
                "chore(release): qualify OpenWrt 25.12.8",
            )
            self.assertIn("25.12.8", config_mod.render_key(cfg, "prBody", {"versions": "25.12.8"}))


class BuiltinAdapterTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"openwrtVersion": "25.12.7", "pkgtype": "apk", "arch": "x86_64",
             "sdkImageBranch": "v25.12.0", "sdkSwap": True},
            {"openwrtVersion": "24.10.8", "pkgtype": "ipk", "arch": "x86_64",
             "sdkImageBranch": "v24.10.5", "sdkSwap": True},
        ]

    def test_plan_advances_both_supported_series(self):
        change = targets_registry.plan(
            {"stable_version": "25.12.8", "oldstable_version": "24.10.9"}, self.rows)
        self.assertEqual(change.versions, ["24.10.9", "25.12.8"])
        by_type = {row["pkgtype"]: row for row in change.rows}
        self.assertEqual(by_type["apk"]["openwrtVersion"], "25.12.8")
        self.assertEqual(by_type["ipk"]["openwrtVersion"], "24.10.9")
        self.assertTrue(by_type["apk"]["sdkSwap"])
        self.assertFalse(change.manual)

    def test_plan_noop_and_manual(self):
        self.assertEqual(targets_registry.plan(
            {"stable_version": "25.12.7", "oldstable_version": "24.10.8"}, self.rows).versions, [])
        change = targets_registry.plan(
            {"stable_version": "26.04.0", "oldstable_version": "25.12.7"}, self.rows)
        self.assertEqual(change.manual, ["26.04.0"])

    def test_apply_writes_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "metadata").mkdir()
            (root / "metadata/openwrt-targets.json").write_text(
                json.dumps({"schemaVersion": 1, "targets": self.rows}, indent=2) + "\n")
            change = targets_registry.plan(
                {"stable_version": "25.12.8", "oldstable_version": "24.10.9"}, self.rows)
            targets_registry.apply(root, change)
            data = json.loads((root / "metadata/openwrt-targets.json").read_text())
            self.assertEqual({row["openwrtVersion"] for row in data["targets"]},
                             {"24.10.9", "25.12.8"})


class RunnerTests(unittest.TestCase):
    def test_builtin_adapter_runner_outputs_and_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "metadata").mkdir()
            (root / "scripts").mkdir()
            (root / "scripts/openwrt_targets.py").write_text(
                render_openwrt_targets.render("pkgtype-sdk"))
            (root / "metadata/openwrt-targets.json").write_text(json.dumps({
                "schemaVersion": 1,
                "targets": [
                    {"openwrtVersion": "25.12.7", "pkgtype": "apk", "arch": "x86_64",
                     "sdkImageBranch": "v25.12.0", "sdkSwap": True},
                    {"openwrtVersion": "24.10.8", "pkgtype": "ipk", "arch": "x86_64",
                     "sdkImageBranch": "v24.10.5", "sdkSwap": True},
                ],
            }, indent=2) + "\n")
            (root / ".github").mkdir()
            (root / ".github/openwrt-release-watch.json").write_text(
                json.dumps({"adapter": "builtin:targets_registry"}))
            versions_file = root / "versions.json"
            versions_file.write_text(json.dumps(
                {"stable_version": "25.12.8", "oldstable_version": "24.10.9"}))
            output = root / "github-output.txt"
            files_output = root / "files.txt"
            rc = runner.main([
                "--root", str(root), "--versions-file", str(versions_file),
                "--github-output", str(output), "--write",
                "--files-output", str(files_output),
            ])
            self.assertEqual(rc, 0)
            out = output.read_text()
            self.assertIn("changed=true", out)
            self.assertIn("versions=24.10.9,25.12.8", out)
            self.assertIn("files=metadata/openwrt-targets.json", out)
            self.assertEqual(files_output.read_text().strip(), "metadata/openwrt-targets.json")
            data = json.loads((root / "metadata/openwrt-targets.json").read_text())
            self.assertEqual({row["openwrtVersion"] for row in data["targets"]},
                             {"24.10.9", "25.12.8"})

    def test_custom_adapter_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / ".github/openwrt-release-watch.json").write_text(
                json.dumps({"adapter": "scripts/adapter.py"}))
            (root / "scripts").mkdir()
            (root / "scripts/adapter.py").write_text(
                "from dataclasses import dataclass\n"
                "from pathlib import Path\n"
                "@dataclass\n"
                "class State:\n"
                "    versions: list\n"
                "def detect(root, index):\n"
                "    versions = [index.get('stable_version')]\n"
                "    return {'changed': True, 'versions': versions, 'manual': ['26.04.0'],\n"
                "            'messages': ['custom hook ran'], 'state': State(versions)}\n"
                "def write(root, detection):\n"
                "    Path(root, 'HOOK.txt').write_text(','.join(detection['state'].versions))\n"
                "    return ['HOOK.txt']\n")
            versions_file = root / "versions.json"
            versions_file.write_text(json.dumps({"stable_version": "25.12.8"}))
            output = root / "out.txt"
            self.assertEqual(runner.main([
                "--root", str(root), "--versions-file", str(versions_file),
                "--github-output", str(output), "--write",
            ]), 0)
            self.assertEqual((root / "HOOK.txt").read_text(), "25.12.8")
            out = output.read_text()
            self.assertIn("changed=true", out)
            self.assertIn("manual=26.04.0", out)
            self.assertIn("files=HOOK.txt", out)


class TemplateTests(unittest.TestCase):
    def test_rendered_profiles_compile_and_carry_markers(self):
        for profile in render_openwrt_targets.PROFILES:
            text = render_openwrt_targets.render(profile)
            compile(text, f"openwrt_targets_{profile}.py", "exec")
            self.assertIn(f'TEMPLATE_PROFILE = "{profile}"', text)
            self.assertIn(f'TEMPLATE_VERSION = "{render_openwrt_targets.VERSION}"', text)
            self.assertNotIn("__TEMPLATE_", text)

    def test_runtime_registry_profile_preserves_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "metadata").mkdir()
            (root / "scripts/openwrt_targets.py").write_text(
                render_openwrt_targets.render("runtime-registry"))
            (root / "metadata/openwrt-targets.json").write_text(json.dumps({
                "schemaVersion": 1,
                "targets": [{"openwrtVersion": "24.10.8", "target": "x86", "subtarget": "64",
                             "packageArch": "x86_64", "pkgtype": "ipk",
                             "rustTarget": "x86_64-unknown-linux-musl", "enabled": True}],
            }))
            spec = importlib.util.spec_from_file_location(
                "template_runtime_registry", root / "scripts/openwrt_targets.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.assertEqual(len(module.entries()), 1)
            self.assertEqual(module.matrix()[0]["branch"], "v24.10.8")


class ActionContractTests(unittest.TestCase):
    def test_action_keeps_pinned_checkout_and_merge_gate(self):
        text = (ROOT / ".github/actions/watch-openwrt/action.yml").read_text()
        self.assertIn("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", text)
        self.assertIn("openwrt_release_automation.runner", text)
        self.assertIn("check-runs?per_page=100", text)
        self.assertIn("gh pr merge", text)
        self.assertIn("gh issue create", text)
        self.assertIn("exit 1", text)
        self.assertNotIn("PIN_PUSH_TOKEN", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)