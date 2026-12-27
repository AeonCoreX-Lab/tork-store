import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import tork_publish as tp  # noqa: E402
import tork_signing as ts  # noqa: E402

_TMP = tempfile.mkdtemp()
KEY = str(Path(_TMP) / "signing.key")
ts.keygen(KEY)


def init_args(tmp, **over):
    base = dict(
        name="my_plugin", title="My Plugin", kind="plugin",
        description="A test plugin.", author="Dev", publisher="dev",
        signing_key=KEY, licence="MIT",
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

    def test_init_without_signing_key_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                tp.cmd_init(init_args(
                    tmp, signing_key=str(Path(tmp) / "missing.key")))

    def test_keygen_and_publisher_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = str(Path(tmp) / "k.key")
            args = type("A", (), {"out": key, "force": False})()
            self.assertEqual(tp.cmd_keygen(args), 0)
            with self.assertRaises(SystemExit):
                tp.cmd_keygen(args)  # refuses overwrite
            pub_args = type("A", (), {
                "id": "dev", "name": "Dev",
                "identity_url": "https://github.com/dev",
                "trust_level": "community", "signing_key": key,
                "out": str(Path(tmp) / "dev.toml"),
                "force": False})()
            self.assertEqual(tp.cmd_publisher(pub_args), 0)
            text = (Path(tmp) / "dev.toml").read_text()
            self.assertIn("identity_signature", text)
            self.assertIn(ts.public_key_of(key), text)

    def test_prebuilt_without_artifact_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                tp.cmd_init(init_args(tmp, distribution="prebuilt"))

    def test_validate_rejects_bad_entry_and_typosquat(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.toml"
            bad.write_text('[package]\nname = "bad"\n')
            self.assertTrue(tp.validate_entry_file(bad))
            index = Path(tmp) / "packages"; index.mkdir()
            pubs = Path(tmp) / "publishers"; pubs.mkdir()
            pub_args = type("A", (), {
                "id": "dev", "name": "Dev",
                "identity_url": "https://github.com/dev",
                "trust_level": "community", "signing_key": KEY,
                "out": str(pubs / "dev.toml"), "force": False})()
            tp.cmd_publisher(pub_args)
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
            pub_args = type("A", (), {
                "id": "dev", "name": "Dev",
                "identity_url": "https://github.com/dev",
                "trust_level": "community", "signing_key": KEY,
                "out": str(Path(tmp) / "dev.toml"),
                "force": False})()
            self.assertEqual(tp.cmd_publisher(pub_args), 0)
            args = type("A", (), {
                "entry": str(Path(tmp) / "my_plugin.toml"),
                "index_checkout": str(checkout), "branch": None,
                "publisher_file": str(Path(tmp) / "dev.toml")})()
            self.assertEqual(tp.cmd_pr(args), 0)
            self.assertTrue(
                (checkout / "index/packages/my_plugin.toml").exists())
            self.assertTrue(
                (checkout / "index/publishers/dev.toml").exists())


if __name__ == "__main__":
    unittest.main()
