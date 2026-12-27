#!/usr/bin/env python3
"""Crates.io-style sparse index for the Tork Store.

The full registry stays available as the generated ``index.json``
(schema 2, unchanged for existing readers: the website build and
older editor versions). Beside it, this module generates a sparse
tree so the editor / Module Hub can fetch one package's metadata
with a single small HTTP GET instead of downloading the whole
index — the same idea as the crates.io sparse index, adapted to a
zero-server static index:

    sparse/config.json                  discovery + layout rules
    sparse/1/a.json                     1-character name
    sparse/2/ab.json                    2-character name
    sparse/3/a/abc.json                 3-character name
    sparse/to/rk/tork_vehicle.json      4+ characters: first two
                                        chars / next two / name

Two deliberate differences from crates.io:

- Files carry a ``.json`` suffix so plain static hosting (GitHub
  Pages, IPFS gateways, any web server) serves them with a JSON
  content type; crates.io relies on its CDN for that.
- Each package file is self-contained: the full index entry plus
  its publisher identity record, so a client can verify the
  mandatory Ed25519 version signature from this one file without
  fetching the publisher registry separately.

The tree is generated, checked in, and freshness-checked in CI
exactly like ``index.json``. A mirror is still just a fork: serve
``index.json`` and ``sparse/`` side by side and clients derive the
sparse base URL from the ``tork/store_index_url`` setting, falling
back to the full index when a mirror has no sparse tree.
"""
import json
from pathlib import Path

SPARSE_SCHEMA = 1
CONFIG_NAME = "config.json"


def sparse_relpath(name):
    """Relative path of a package's sparse file, crates.io layout."""
    name = str(name)
    if len(name) == 1:
        return f"1/{name}.json"
    if len(name) == 2:
        return f"2/{name}.json"
    if len(name) == 3:
        return f"3/{name[0]}/{name}.json"
    return f"{name[:2]}/{name[2:4]}/{name}.json"


def _dump(payload):
    return json.dumps(payload, indent=2, ensure_ascii=False,
                      sort_keys=True) + "\n"


def build_sparse(entries, publishers):
    """Returns {relative_path: file_text} for the whole sparse
    tree, deterministic for a given index. ``entries`` are parsed
    index entries, ``publishers`` the {id: record} registry."""
    files = {}
    config = {
        "schema": SPARSE_SCHEMA,
        "store": "Tork Store",
        "layout": "crates-io-style",
        "full_index": "index.json",
        "package_path": (
            "1/{name}.json for 1-char names, 2/{name}.json for "
            "2-char, 3/{first}/{name}.json for 3-char, otherwise "
            "{first2}/{next2}/{name}.json"),
        "package_count": len(entries),
    }
    files[CONFIG_NAME] = _dump(config)
    for entry in sorted(entries, key=lambda e: e["package"]["name"]):
        pkg = entry["package"]
        payload = {
            "schema": SPARSE_SCHEMA,
            "store": "Tork Store",
            "publisher": publishers.get(pkg.get("publisher", "")),
            "entry": entry,
        }
        files[sparse_relpath(pkg["name"])] = _dump(payload)
    return files


def write_sparse(entries, publishers, out_dir):
    """Write the sparse tree under out_dir, removing stale
    generated files. Returns the sorted relative paths written."""
    out = Path(out_dir)
    files = build_sparse(entries, publishers)
    for rel, text in files.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if out.is_dir():
        for path in sorted(out.rglob("*.json")):
            rel = path.relative_to(out).as_posix()
            if rel not in files:
                path.unlink()
        # Prune directories left empty by stale removal.
        for path in sorted(out.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    return sorted(files)


def check_sparse(entries, publishers, sparse_dir):
    """Freshness check: returns a list of errors (empty = the
    checked-in tree matches the index exactly)."""
    sparse = Path(sparse_dir)
    if not sparse.is_dir():
        return [f"sparse index {sparse} missing: generate it with "
                "validate_index.py --emit-sparse"]
    expected = build_sparse(entries, publishers)
    errors = []
    for rel, text in sorted(expected.items()):
        path = sparse / rel
        if not path.is_file():
            errors.append(f"sparse/{rel} missing (stale sparse "
                          "index; regenerate with --emit-sparse)")
        elif path.read_text(encoding="utf-8") != text:
            errors.append(f"sparse/{rel} differs from the index "
                          "(stale sparse index; regenerate with "
                          "--emit-sparse)")
    for path in sorted(sparse.rglob("*.json")):
        rel = path.relative_to(sparse).as_posix()
        if rel not in expected:
            errors.append(f"sparse/{rel} is not in the index "
                          "(stale sparse file; regenerate with "
                          "--emit-sparse)")
    return errors
