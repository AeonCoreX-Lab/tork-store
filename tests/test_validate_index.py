import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import tork_signing as ts  # noqa: E402
import validate_index as v  # noqa: E402

# One real Ed25519 keypair for the whole suite (openssl-backed).
_TMP = tempfile.mkdtemp()
KEY = str(Path(_TMP) / "signing.key")
PUBLIC = ts.keygen(KEY)
REPO = "https://git.example.com/example/demo_pack"
SHA = "a" * 64

GOOD = """
[package]
name = "demo_pack"
title = "Demo Pack"
kind = "asset"
description = "A demo asset pack."
author = "Example"\npublisher = "example"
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
signature = "%s"
""" % (SHA, ts.sign(ts.entry_payload(
    "demo_pack", "1.0.0", "example", REPO, "v1.0.0", "prebuilt",
    REPO + "/releases/v1.zip", SHA), KEY))

PUBLISHER = """
[publisher]
id = "example"
name = "Example"
identity_url = "https://git.example.com/example"
public_key = "%s"
trust_level = "community"
identity_signature = "%s"
""" % (PUBLIC, ts.sign(ts.publisher_payload(
    "example", "Example", "https://git.example.com/example",
    PUBLIC), KEY))


def run(files, publishers=None):
    with tempfile.TemporaryDirectory() as tmp:
        packages = Path(tmp) / "packages"; packages.mkdir()
        pubs = Path(tmp) / "publishers"; pubs.mkdir()
        for name, text in files.items():
            (packages / name).write_text(text)
        for name, text in ({"example.toml": PUBLISHER}
                           if publishers is None
                           else publishers).items():
            (pubs / name).write_text(text)
        return v.load_index(packages)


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

    def test_unsigned_version_fails(self):
        bad = "\n".join(line for line in GOOD.splitlines()
                        if not line.startswith("signature"))
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("signature is mandatory" in e
                            for e in errors))

    def test_bad_signature_fails(self):
        bad = GOOD.replace('version = "1.0.0"', 'version = "1.0.1"')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("does not verify" in e for e in errors))

    def test_unregistered_publisher_fails(self):
        _, errors = run({"demo_pack.toml": GOOD}, publishers={})
        self.assertTrue(any("publisher registry" in e
                            or "not in the publisher registry" in e
                            for e in errors))

    def test_missing_publisher_field_fails(self):
        bad = GOOD.replace('publisher = "example"\n', "")
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(any("publisher is mandatory" in e
                            for e in errors))

    def test_bad_identity_signature_fails(self):
        bad_pub = PUBLISHER.replace('name = "Example"',
                                    'name = "Impostor"')
        _, errors = run({"demo_pack.toml": GOOD},
                        publishers={"example.toml": bad_pub})
        self.assertTrue(any("identity_signature does not verify"
                            in e for e in errors))

    def test_bad_trust_level_fails(self):
        bad_pub = PUBLISHER.replace('"community"', '"superuser"')
        _, errors = run({"demo_pack.toml": GOOD},
                        publishers={"example.toml": bad_pub})
        self.assertTrue(any("trust_level" in e for e in errors))

    def test_bad_platform_fails(self):
        bad = GOOD.replace('"linux-x86_64"', '"amiga"')
        _, errors = run({"demo_pack.toml": bad})
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()


class MldsaLegTest(unittest.TestCase):
    def test_mldsa_hex_form(self):
        import sys
        sys.path.insert(0, "tools")
        import tork_signing as ts
        good = "mldsa65:" + "ab" * ts.MLDSA65_SIG_BYTES
        self.assertTrue(ts.mldsa_hex(good, ts.MLDSA65_SIG_BYTES,
                                     "mldsa65:"))
        self.assertFalse(ts.mldsa_hex("mldsa65:abcd",
                                      ts.MLDSA65_SIG_BYTES, "mldsa65:"))
        self.assertFalse(ts.mldsa_hex(good.upper().replace(
            "MLDSA65:", "mldsa65:"), ts.MLDSA65_SIG_BYTES, "mldsa65:"))
