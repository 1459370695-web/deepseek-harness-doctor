import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/repair-deepseek-harness/scripts"
sys.path.insert(0, str(SCRIPTS))
import audit


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.profile = self.home / "profiles/desktop"
        self.profile.mkdir(parents=True)
        self.patch = self.profile / "cordis.patch.yml"
        self.patch.write_text("[]")
        self.package = self.profile / "package.json"
        self.package.write_text('{"dsh":{"profile":{"bundles":[]}}}')
        self.index = self.home / "storages/workspace.json"
        self.index.parent.mkdir()
        self.rows = {"private-project": {"path": str(self.home), "sessionIds": ["private-id"]}}
        self.save()

    def save(self):
        self.index.write_text(json.dumps({"global": {"defaultWorkspaceId": "private-project"},
                                         "tables": {"workspaces": self.rows}}))

    def run_check(self):
        return audit.audit(self.home)

    def test_healthy_and_private(self):
        result = self.run_check()
        self.assertEqual(result["findings"], [])
        self.assertNotIn("private-", json.dumps(result))
        self.assertNotIn(str(self.home), json.dumps(result))

    def test_all_core_ids(self):
        for name in audit.CORE:
            self.patch.write_text(f"- id: {name}\n  disabled: true")
            self.assertIn("CHECK_CORE_OVERRIDE", self.run_check()["findings"])

    def test_distinct_targets(self):
        self.patch.write_text("- id: dsh-prompt-commands\n  disabled: true\n- id: commands\n  disabled: false")
        self.assertEqual(self.run_check()["findings"], [])

    def test_uncertain_yaml(self):
        for value in ['"true"', '!!js true', 'true\n- id: commands\n  disabled: false', '[']:
            self.patch.write_text("- id: commands\n  disabled: " + value)
            self.assertEqual(self.run_check()["findings"], ["REVIEW_PATCH"])

    def test_nondefault_directory(self):
        self.rows["other"] = {"path": str(self.home / "absent"), "sessionIds": []}
        self.save()
        report = self.run_check()
        self.assertEqual(report["workspace"]["directory_issues"][0]["row"], 2)
        self.assertEqual(report["workspace"]["default_directory"], "ok")
        self.assertIn("CHECK_WORKSPACE_PATH", report["findings"])

    def test_equal_totals_different_ids(self):
        old = self.home / "old"
        old.write_bytes(self.index.read_bytes())
        self.rows["private-project"]["sessionIds"] = ["replacement"]
        self.save()
        report = audit.audit(self.home, old)
        self.assertEqual(report["comparison"], {"retained": 0, "missing": 1, "added": 1})
        self.assertIn("STOP_INDEX_CHANGED", report["findings"])

    def test_duplicate_entries(self):
        self.rows["private-project"]["sessionIds"] *= 2
        self.save()
        self.assertIn("CHECK_DUPLICATES", self.run_check()["findings"])

    def test_link_target_and_privacy(self):
        self.package.write_text('{"dsh":{"profile":{"bundles":["secret-pkg"]}},'
                                '"dependencies":{"secret-pkg":"link:../src"}}')
        src = self.profile.parent / "src"
        src.mkdir()
        (src / "package.json").write_text("{}")
        dest = self.profile / "node_modules/secret-pkg"
        dest.mkdir(parents=True)
        report = self.run_check()
        self.assertIn("CHECK_PLUGIN_LINK", report["findings"])
        self.assertNotIn("secret-pkg", json.dumps(report))
        (dest / "package.json").write_text("{}")
        self.assertFalse(self.run_check()["plugins"]["links"][0]["same_file"])
        (dest / "package.json").unlink()
        dest.rmdir()
        dest.symlink_to(src)
        self.assertEqual(self.run_check()["findings"], [])
        (src / "package.json").unlink()
        self.assertIn("CHECK_PLUGIN_LINK", self.run_check()["findings"])

    def test_partial_data(self):
        self.package.unlink()
        self.index.write_text("broken")
        self.patch.write_text("- id: commands\n  disabled: true")
        report = self.run_check()
        self.assertEqual(set(report["findings"]), {"REVIEW_INDEX", "REVIEW_PLUGINS", "CHECK_CORE_OVERRIDE"})

    def test_strict_without_yaml(self):
        result = subprocess.run([sys.executable, "-E", "-S", str(SCRIPTS / "audit.py"),
                                 "--strict", "--home", str(self.home)], capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["patch"]["status"], "needs_pyyaml")


if __name__ == "__main__":
    unittest.main()
