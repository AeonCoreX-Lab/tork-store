"""Sparse index tests: crates.io layout, self-contained package
files, deterministic generation, stale detection."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import sparse_index as si  # noqa: E402
import validate_index as vi  # noqa: E402

PUBLISHERS = {"aeoncorex": {"id": "aeoncorex", "name": "AeonCoreX"}}


def entry(name):
    return {"package": {"name": name, "publisher": "aeoncorex"},
            "versions": [{"version": "0.1.0"}]}


class RelpathTest(unittest.TestCase):
    def test_crates_io_layout(self):
        self.assertEqual(si.sparse_relpath("a"), "1/a.json")
        self.assertEqual(si.sparse_relpath("ab"), "2/ab.json")
        self.assertEqual(si.sparse_relpath("abc"), "3/a/abc.json")
        self.assertEqual(si.sparse_relpath("abcd"),
                         "ab/cd/abcd.json")
        self.assertEqual(si.sparse_relpath("tork_vehicle"),
                         "to/rk/tork_vehicle.json")
        self.assertEqual(si.sparse_relpath("serde"),
                         "se/rd/serde.json")


class BuildTest(unittest.TestCase):
    def test_package_file_is_self_contained(self):
        files = si.build_sparse([entry("tork_vehicle")], PUBLISHERS)
        payload = json.loads(files["to/rk/tork_vehicle.json"])
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["entry"]["package"]["name"],
                         "tork_vehicle")
        # Publisher record rides along so signature verification
        # needs no second fetch.
        self.assertEqual(payload["publisher"]["id"], "aeoncorex")
        config = json.loads(files["config.json"])
        self.assertEqual(config["full_index"], "index.json")
        self.assertEqual(config["package_count"], 1)

    def test_deterministic(self):
        entries = [entry("b_pkg"), entry("a_pkg")]
        self.assertEqual(si.build_sparse(entries, PUBLISHERS),
                         si.build_sparse(entries[::-1], PUBLISHERS))


class WriteCheckTest(unittest.TestCase):
    def test_write_then_check_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            written = si.write_sparse([entry("tork_vehicle")],
                                      PUBLISHERS, tmp)
            self.assertIn("to/rk/tork_vehicle.json", written)
            self.assertEqual(
                si.check_sparse([entry("tork_vehicle")],
                                PUBLISHERS, tmp), [])

    def test_stale_and_missing_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            si.write_sparse([entry("tork_vehicle")], PUBLISHERS, tmp)
            # Index gains a package the tree does not have.
            errors = si.check_sparse(
                [entry("tork_vehicle"), entry("new_pkg")],
                PUBLISHERS, tmp)
            self.assertTrue(any("missing" in e for e in errors))
            # Tree keeps a package the index dropped.
            errors = si.check_sparse([], PUBLISHERS, tmp)
            self.assertTrue(any("not in the index" in e
                                for e in errors))

    def test_write_removes_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            si.write_sparse([entry("old_pkg")], PUBLISHERS, tmp)
            si.write_sparse([entry("new_pkg")], PUBLISHERS, tmp)
            self.assertFalse(
                (Path(tmp) / "ol/d_/old_pkg.json").exists())
            self.assertEqual(
                si.check_sparse([entry("new_pkg")], PUBLISHERS, tmp),
                [])


class RealIndexTest(unittest.TestCase):
    def test_checked_in_tree_is_fresh(self):
        root = Path(__file__).resolve().parent.parent
        entries, errors = vi.load_index(root / "index" / "packages")
        self.assertEqual(errors, [])
        publishers, errors = vi.load_publishers(
            root / "index" / "publishers")
        self.assertEqual(errors, [])
        self.assertEqual(
            si.check_sparse(entries, publishers, root / "sparse"), [])


if __name__ == "__main__":
    unittest.main()
