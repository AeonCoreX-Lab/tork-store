import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import tork_publish as tp  # noqa: E402


def init_args(tmp, **over):
    base = dict(
        name="my_plugin", title="My Plugin", kind="plugin",
        description="A test plugin.", author="Dev", licence="MIT",
        category="gameplay", tags="gameplay,test", homepage="",
        repository="https://github.com/dev/my_plugin", ref="v1.0.0",
        engine="0.1.x", platforms=None, never_default=False,
        version="1.0.0", distribution="source", artifact=None,
        artifact_url=None, notes="", out=str(Path(tmp) / "my_plugin.toml"),
        force=False)
    base.update(over)
    return type("A", (), base)()


class TorkPublishTest(unittest.TestCase):
    def test_init_source_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(tp.cmd_init(init_args(tmp)), 0)
            entry = Path(tmp) / "my_plugin.toml"
            self.assertEqual(tp.validate_entry_file(entry), [])

    def test_init_prebuilt_computes_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "pkg.tar.gz"
            artifact.write_bytes(b"tork" * 100)
            args = init_args(
                tmp, distribution="prebuilt", artifact=str(artifact),
                artifact_url="https://example.com/pkg.tar.gz")
            self.assertEqual(tp.cmd_init(args), 0)
            text = (Path(tmp) / "my_plugin.toml").read_text()
            self.assertIn(hashlib.sha256(b"tork" * 100).hexdigest(), text)
            self.assertIn("size_bytes = 400", text)

    def test_prebuilt_without_artifact_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                tp.cmd_init(init_args(tmp, distribution="prebuilt"))

    def test_validate_rejects_bad_entry_and_typosquat(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.toml"
            bad.write_text('[package]\nname = "bad"\n')
            self.assertTrue(tp.validate_entry_file(bad))
            index = Path(tmp) / "index"; index.mkdir()
            (index / "my-plugin.toml").write_text("")
            entry = Path(tmp) / "my_plugin.toml"
            tp.cmd_init(init_args(tmp))
            errors = tp.validate_entry_file(entry, index)
            self.assertTrue(any("confusable" in e for e in errors))

    def test_pr_copies_and_validates_whole_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            tp.cmd_init(init_args(tmp))
            checkout = Path(tmp) / "store"
            (checkout / "index" / "packages").mkdir(parents=True)
            args = type("A", (), {
                "entry": str(Path(tmp) / "my_plugin.toml"),
                "index_checkout": str(checkout), "branch": None})()
            self.assertEqual(tp.cmd_pr(args), 0)
            self.assertTrue(
                (checkout / "index/packages/my_plugin.toml").exists())


if __name__ == "__main__":
    unittest.main()
