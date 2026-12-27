import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import validate_index as v  # noqa: E402

GOOD = """
[package]
name = "demo_pack"
title = "Demo Pack"
kind = "asset"
description = "A demo asset pack."
author = "Example"
licence = "MIT"
category = "art"
tags = ["demo"]

[source]
repository = "https://git.example.com/example/demo_pack"
ref = "v1.0.0"

[compatibility]
engine = "0.1.x"
platforms = ["linux-x86_64"]

[[versions]]
version = "1.0.0"
distribution = "prebuilt"
artifact_url = "https://git.example.com/example/demo_pack/releases/v1.zip"
sha256 = "%s"
""" % ("a" * 64)


def run(files):
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in files.items():
            Path(tmp, name).write_text(text)
        return v.load_index(tmp)


class ValidateIndex(unittest.TestCase):
    def test_good_entry_passes(self):
        entries, errors = run({"demo_pack.toml": GOOD})
        self.assertEqual(errors, [])
        self.assertEqual(len(entries), 1)

    def test_prebuilt_without_checksum_fails(self):
        bad = GOOD.replace('sha256 = "%s"' % ("a" * 64), "")
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("sha256" in e for e in errors))

    def test_filename_mismatch_fails(self):
        _, errors = run({"other.toml": GOOD})
        self.assertTrue(any("file name" in e for e in errors))

    def test_unknown_key_fails(self):
        bad = GOOD.replace('tags = ["demo"]',
                           'tags = ["demo"]\nprice = 5')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("unknown key" in e for e in errors))

    def test_typosquat_name_fails(self):
        other = GOOD.replace("demo_pack", "demo-pack")
        _, errors = run({"demo_pack.toml": GOOD,
                         "demo-pack.toml": other})
        self.assertTrue(any("confusable" in e for e in errors))

    def test_overview_documentation_dependencies_pass(self):
        good = GOOD.replace(
            'tags = ["demo"]',
            'tags = ["demo"]\noverview = "Longer overview."\n'
            'documentation = "https://example.com/docs"')
        good += '\n[dependencies]\ndemo_pack = ">=1.0.0"\n'
        _, errors = run({"demo_pack.toml": good})
        self.assertTrue(any("itself" in e for e in errors))

    def test_unlisted_dependency_fails(self):
        bad = GOOD + '\n[dependencies]\nmissing_pack = ">=1.0.0"\n'
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("not in" in e for e in errors))

    def test_bad_documentation_url_fails(self):
        bad = GOOD.replace('tags = ["demo"]',
                           'tags = ["demo"]\n'
                           'documentation = "http://example.com"')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("documentation" in e for e in errors))

    def test_logo_and_author_url_pass(self):
        good = GOOD.replace('tags = ["demo"]',
            'tags = ["demo"]\nlogo = "https://example.com/logo.png"\n'
            'author_url = "https://example.com/dev"')
        _, errors = run({"demo_pack.toml": good})
        self.assertEqual(errors, [])

    def test_bad_logo_and_author_url_fail(self):
        bad = GOOD.replace('tags = ["demo"]',
            'tags = ["demo"]\nlogo = "http://example.com/logo.gif"\n'
            'author_url = "http://example.com/dev"')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("logo" in e for e in errors))
        self.assertTrue(any("author_url" in e for e in errors))

    def test_bad_platform_fails(self):
        bad = GOOD.replace('"linux-x86_64"', '"amiga"')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
