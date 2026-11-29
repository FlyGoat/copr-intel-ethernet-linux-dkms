import copy
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("update-drivers.py")


class IdpfReleaseTest(unittest.TestCase):
    def setUp(self):
        self.namespace = runpy.run_path(str(SCRIPT))
        self.refresh = self.namespace["refresh"]
        self.globals = self.refresh.__globals__
        repo = SCRIPT.resolve().parent.parent
        manifest = json.loads((repo / "drivers.json").read_text())
        self.driver = next(d for d in manifest["drivers"] if d["name"] == "idpf")
        self.driver.update(
            version="1.0.15", tag="v1.0.15", asset="idpf-1.0.15.tar.gz"
        )
        self.data = {"drivers": [self.driver]}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.spec = Path(directory.name) / self.driver["spec"]
        self.spec.write_text("Version: 1.0.15\nRelease: 1%{?dist}\n%changelog\n")
        patcher = patch.dict(self.globals, ROOT=directory.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def refresh_from(self, upstream_tag):
        with patch.dict(self.globals):
            def digest(asset):
                self.archive_url = asset["browser_download_url"]
                return "f" * 64

            self.globals["latest_release"] = lambda _: {"tag_name": upstream_tag}
            self.globals["asset_sha256"] = digest
            return self.refresh(self.data, {"idpf"})

    def test_release_alias_keeps_archive_manifest_and_spec_aligned(self):
        self.assertTrue(self.refresh_from("release-v3.3"))
        self.assertEqual(self.driver["tag"], "v1.0.16")
        self.assertEqual(self.driver["asset"], "idpf-1.0.16.tar.gz")
        self.assertTrue(self.archive_url.endswith("/v1.0.16/idpf-1.0.16.tar.gz"))
        self.assertEqual(self.driver["sha256"], "f" * 64)
        self.namespace["validate_local"](self.data)
        self.assertFalse(self.refresh_from("release-v3.3"))

    def test_regular_release_is_not_pinned(self):
        self.assertTrue(self.refresh_from("v1.0.17"))
        self.assertEqual(self.driver["tag"], "v1.0.17")
        self.assertTrue(self.archive_url.endswith("/v1.0.17/idpf-1.0.17.tar.gz"))
        self.namespace["validate_local"](self.data)

    def test_old_alias_does_not_downgrade_newer_installable_version(self):
        self.refresh_from("v1.0.17")
        before = copy.deepcopy(self.data)
        spec = self.spec.read_text()
        self.assertFalse(self.refresh_from("release-v3.3"))
        self.assertEqual(self.data, before)
        self.assertEqual(self.spec.read_text(), spec)


if __name__ == "__main__":
    unittest.main()
