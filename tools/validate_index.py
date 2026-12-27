#!/usr/bin/env python3
"""Validate the Tork Store decentralised index.

One TOML entry per package under index/packages/<name>.toml and
one identity record per publisher under index/publishers/<id>.toml.
The index is data only: packages live in their publishers' own
repositories (any git host) and artifacts are fetched from the
publisher's release hosting, verified against the SHA-256 pin in
the entry. This script is the automated check that runs on every
publish pull request; merging stays a maintainer decision.

Signature and publisher identity verification are mandatory here
(modelled on the Spore registry, where signing is opt-in): every
publisher record carries an Ed25519 public key plus a self-signed
identity proof, and every package version carries a signature by
its publisher's registered key over the canonical entry payload.
Both are verified cryptographically; unsigned or badly signed
entries are validation errors and cannot merge.

Usage:
  validate_index.py [--emit-json PATH] [--emit-sparse DIR]
                    [--check-sparse DIR] [INDEX_DIR]
  INDEX_DIR defaults to index/packages; publisher records are read
  from the sibling index/publishers directory.
"""
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sparse_index as si  # noqa: E402
import tork_signing as ts  # noqa: E402

KINDS = {"plugin", "asset", "module", "template"}
DISTRIBUTIONS = {"source", "prebuilt", "builtin"}
PLATFORMS = {
    "linux-x86_64", "linux-arm64", "windows-x86_64", "windows-arm64",
    "macos-arm64", "android-arm64", "googlebook-x86_64",
    "googlebook-arm64", "web",
}
SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
PACKAGE_KEYS = {"name", "title", "kind", "description", "author",
                "publisher", "licence", "category", "tags", "homepage",
                "overview", "documentation", "logo", "author_url"}
SOURCE_KEYS = {"repository", "ref"}
COMPAT_KEYS = {"engine", "platforms"}
VERSION_KEYS = {"version", "distribution", "artifact_url", "sha256",
                "size_bytes", "notes", "released", "signature",
                "mldsa_signature", "sha384"}
PUBLISHER_KEYS = {"id", "name", "identity_url", "public_key",
                  "trust_level", "identity_signature", "mldsa_public_key"}
TRUST_LEVELS = {"official", "verified", "community"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
POLICY_KEYS = {"never_default"}


def _check_keys(section, allowed, where, errors):
    for key in section:
        if key not in allowed:
            errors.append(f"{where}: unknown key '{key}'")


def _https(value):
    return isinstance(value, str) and value.startswith("https://")


def validate_publisher(path, data):
    """One publisher identity record. Identity verification is
    mandatory: a registered Ed25519 key, an https identity URL the
    maintainer checks at review time, a trust level, and a
    self-signed identity proof binding id + name + identity URL +
    key (proving the publisher holds the private half)."""
    errors = []
    where = path.name
    for section in data:
        if section != "publisher":
            errors.append(f"{where}: unknown section '[{section}]'")
    pub = data.get("publisher", {})
    _check_keys(pub, PUBLISHER_KEYS, where + " [publisher]", errors)
    pid = str(pub.get("id", ""))
    if not SLUG.match(pid):
        errors.append(f"{where}: publisher id must be a lowercase slug")
    if path.stem != pid:
        errors.append(f"{where}: file name must match publisher id "
                      f"'{pid}'")
    if not str(pub.get("name", "")).strip():
        errors.append(f"{where}: publisher.name is required")
    if not _https(pub.get("identity_url", "")):
        errors.append(f"{where}: publisher.identity_url must be https "
                      "(the public identity a maintainer verifies, "
                      "e.g. your git-host organisation page)")
    if pub.get("trust_level") not in TRUST_LEVELS:
        errors.append(f"{where}: trust_level must be one of "
                      f"{sorted(TRUST_LEVELS)} (official/verified are "
                      "maintainer-granted at review)")
    public_key = str(pub.get("public_key", ""))
    if not ts.ed25519_hex(public_key, 64):
        errors.append(f"{where}: public_key must be an Ed25519 public "
                      "key ('ed25519:' + 64 lowercase hex)")
    signature = str(pub.get("identity_signature", ""))
    if not ts.ed25519_hex(signature, 128):
        errors.append(f"{where}: identity_signature is mandatory "
                      "('ed25519:' + 128 lowercase hex, signing the "
                      "canonical publisher payload)")
    elif ts.ed25519_hex(public_key, 64):
        payload = ts.publisher_payload(
            pid, str(pub.get("name", "")),
            str(pub.get("identity_url", "")), public_key)
        result = ts.verify(payload, signature, public_key)
        if result is None:
            errors.append(f"{where}: no Ed25519 implementation "
                          "available to verify identity_signature "
                          "(install cryptography or openssl); "
                          "refusing to accept it unverified")
        elif not result:
            errors.append(f"{where}: identity_signature does not "
                          "verify against public_key")
    return errors


def load_publishers(publishers_dir):
    """Returns ({id: record}, errors). The registry is mandatory:
    a missing directory is an error, not an empty registry."""
    publishers, errors = {}, []
    directory = Path(publishers_dir)
    if not directory.is_dir():
        return publishers, [f"publisher registry {directory} missing: "
                            "publisher identity records are mandatory"]
    seen_normalised = {}
    for path in sorted(directory.glob("*.toml")):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path.name}: TOML parse error: {exc}")
            continue
        errors.extend(validate_publisher(path, data))
        record = data.get("publisher", {})
        pid = str(record.get("id", path.stem))
        if pid in publishers:
            errors.append(f"{path.name}: duplicate publisher id '{pid}'")
        normalised = re.sub(r"[-_]", "", pid)
        if normalised in seen_normalised and \
                seen_normalised[normalised] != pid:
            errors.append(f"{path.name}: publisher id '{pid}' is "
                          f"confusable with "
                          f"'{seen_normalised[normalised]}' "
                          "(anti-typosquatting)")
        seen_normalised[normalised] = pid
        publishers[pid] = record
    if not publishers and not errors:
        errors.append("publisher registry is empty")
    return publishers, errors


def validate_entry(path, data, publishers=None):
    """publishers: {id: record} from load_publishers. When given,
    the entry's publisher must be registered and every version
    signature is verified cryptographically against that
    publisher's key. When None (single-entry check without an
    index), publisher/signature presence and form are still
    mandatory; cryptographic verification happens in CI."""
    errors = []
    where = path.name
    for section in data:
        if section not in {"package", "source", "compatibility",
                           "versions", "policy", "dependencies"}:
            errors.append(f"{where}: unknown section '[{section}]'")
    pkg = data.get("package", {})
    _check_keys(pkg, PACKAGE_KEYS, where + " [package]", errors)
    name = pkg.get("name", "")
    if not SLUG.match(str(name)):
        errors.append(f"{where}: name must be a lowercase slug")
    if path.stem != name:
        errors.append(f"{where}: file name must match package name '{name}'")
    if pkg.get("kind") not in KINDS:
        errors.append(f"{where}: kind must be one of {sorted(KINDS)}")
    for field in ("title", "description", "author", "licence", "category"):
        if not str(pkg.get(field, "")).strip():
            errors.append(f"{where}: package.{field} is required")
    publisher_id = str(pkg.get("publisher", ""))
    if not SLUG.match(publisher_id):
        errors.append(f"{where}: package.publisher is mandatory and "
                      "must be a registered publisher id (lowercase "
                      "slug, see index/publishers/)")
    publisher = None
    if publishers is not None and SLUG.match(publisher_id):
        publisher = publishers.get(publisher_id)
        if publisher is None:
            errors.append(f"{where}: publisher '{publisher_id}' is not "
                          "in the publisher registry (register "
                          f"index/publishers/{publisher_id}.toml first; "
                          "identity verification is mandatory)")
    if len(str(pkg.get("description", ""))) > 240:
        errors.append(f"{where}: description over 240 characters")
    tags = pkg.get("tags", [])
    if not isinstance(tags, list) or not all(
            isinstance(t, str) and SLUG.match(t) for t in tags):
        errors.append(f"{where}: tags must be a list of slugs")
    if "homepage" in pkg and not _https(pkg["homepage"]):
        errors.append(f"{where}: homepage must be https")
    if "documentation" in pkg and not _https(pkg["documentation"]):
        errors.append(f"{where}: documentation must be https")
    if "author_url" in pkg and not _https(pkg["author_url"]):
        errors.append(f"{where}: author_url must be https")
    if "logo" in pkg:
        logo = str(pkg["logo"])
        path = logo.split("?", 1)[0].split("#", 1)[0].lower()
        if not _https(logo) or not path.endswith(
                (".png", ".jpg", ".jpeg", ".webp", ".svg")):
            errors.append(f"{where}: logo must be an https image URL "
                          "(png/jpg/webp/svg)")
    if "overview" in pkg and not (
            isinstance(pkg["overview"], str)
            and 0 < len(pkg["overview"].strip()) <= 2000):
        errors.append(f"{where}: overview must be 1-2000 characters")

    deps = data.get("dependencies", {})
    if not isinstance(deps, dict):
        errors.append(f"{where}: [dependencies] must be a table")
        deps = {}
    for dep, req in deps.items():
        if not SLUG.match(str(dep)):
            errors.append(f"{where}: dependency '{dep}' is not a slug")
        if dep == name:
            errors.append(f"{where}: package cannot depend on itself")
        if not str(req).strip():
            errors.append(
                f"{where}: dependency '{dep}' needs a version "
                "requirement")

    src = data.get("source", {})
    _check_keys(src, SOURCE_KEYS, where + " [source]", errors)
    if not _https(src.get("repository", "")):
        errors.append(f"{where}: source.repository must be an https git URL")
    if not str(src.get("ref", "")).strip():
        errors.append(f"{where}: source.ref (tag or commit) is required")

    compat = data.get("compatibility", {})
    _check_keys(compat, COMPAT_KEYS, where + " [compatibility]", errors)
    if not str(compat.get("engine", "")).strip():
        errors.append(f"{where}: compatibility.engine is required")
    platforms = compat.get("platforms", [])
    if not platforms or not set(platforms) <= PLATFORMS:
        errors.append(f"{where}: platforms must be a non-empty subset of "
                      f"{sorted(PLATFORMS)}")

    policy = data.get("policy", {})
    _check_keys(policy, POLICY_KEYS, where + " [policy]", errors)
    if "never_default" in policy and not isinstance(
            policy["never_default"], bool):
        errors.append(f"{where}: policy.never_default must be a boolean")

    versions = data.get("versions", [])
    if not isinstance(versions, list) or not versions:
        errors.append(f"{where}: at least one [[versions]] entry required")
        versions = []
    seen = set()
    for v in versions:
        _check_keys(v, VERSION_KEYS, where + " [[versions]]", errors)
        ver = str(v.get("version", ""))
        if not SEMVER.match(ver):
            errors.append(f"{where}: version '{ver}' is not semver")
        if ver in seen:
            errors.append(f"{where}: duplicate version '{ver}'")
        seen.add(ver)
        if "released" in v and not DATE.match(str(v["released"])):
            errors.append(f"{where}: released must be YYYY-MM-DD")
        dist = v.get("distribution")
        if dist not in DISTRIBUTIONS:
            errors.append(f"{where}: distribution must be one of "
                          f"{sorted(DISTRIBUTIONS)}")
        if dist == "prebuilt":
            if not _https(v.get("artifact_url", "")):
                errors.append(f"{where}: prebuilt {ver} needs https "
                              "artifact_url")
            if not SHA256.match(str(v.get("sha256", ""))):
                errors.append(f"{where}: prebuilt {ver} needs a 64-hex "
                              "sha256 pin")
        signature = str(v.get("signature", ""))
        if not ts.ed25519_hex(signature, 128):
            errors.append(f"{where}: version {ver} signature is "
                          "mandatory ('ed25519:' + 128 lowercase hex, "
                          "signed by the publisher's registered key; "
                          "unsigned versions cannot merge)")
        elif publisher is not None:
            payload = ts.entry_payload(
                str(name), ver, publisher_id,
                str(src.get("repository", "")), str(src.get("ref", "")),
                str(dist), str(v.get("artifact_url", "")),
                str(v.get("sha256", "")))
            result = ts.verify(payload, signature,
                               str(publisher.get("public_key", "")))
            if result is None:
                errors.append(f"{where}: no Ed25519 implementation "
                              f"available to verify version {ver} "
                              "signature (install cryptography or "
                              "openssl); refusing to accept it "
                              "unverified")
            elif not result:
                errors.append(f"{where}: version {ver} signature does "
                              f"not verify against publisher "
                              f"'{publisher_id}' registered key")
        sha384 = str(v.get("sha384", ""))
        if sha384 and not re.fullmatch(r"[0-9a-f]{96}", sha384):
            errors.append(f"{where}: version {ver} sha384 must be "
                          "96 lowercase hex when present")
        mldsa_sig = str(v.get("mldsa_signature", ""))
        if mldsa_sig:
            if not ts.mldsa_hex(mldsa_sig, ts.MLDSA65_SIG_BYTES,
                                "mldsa65:"):
                errors.append(f"{where}: version {ver} "
                              "mldsa_signature must be 'mldsa65:' + "
                              "6618 lowercase hex (ML-DSA-65)")
            elif publisher is None or not ts.mldsa_hex(
                    str(publisher.get("mldsa_public_key", "")),
                    ts.MLDSA65_PK_BYTES, "mldsa65:"):
                errors.append(f"{where}: version {ver} carries "
                              "mldsa_signature but publisher has no "
                              "registered mldsa_public_key")
            else:
                payload = ts.entry_payload(
                    str(name), ver, publisher_id,
                    str(src.get("repository", "")),
                    str(src.get("ref", "")), str(dist),
                    str(v.get("artifact_url", "")),
                    str(v.get("sha256", "")))
                result = ts.verify_mldsa(
                    payload, mldsa_sig,
                    str(publisher.get("mldsa_public_key", "")))
                if result is None:
                    errors.append(f"{where}: no ML-DSA implementation "
                                  f"available to verify version {ver} "
                                  "mldsa_signature; refusing to "
                                  "accept it unverified")
                elif not result:
                    errors.append(f"{where}: version {ver} "
                                  "mldsa_signature does not verify")
    return errors


def load_index(index_dir, publishers_dir=None):
    entries, errors = [], []
    if publishers_dir is None:
        publishers_dir = Path(index_dir).parent / "publishers"
    publishers, publisher_errors = load_publishers(publishers_dir)
    errors.extend(publisher_errors)
    seen_names, seen_normalised = {}, {}
    for path in sorted(Path(index_dir).glob("*.toml")):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # parse error is a validation error
            errors.append(f"{path.name}: TOML parse error: {exc}")
            continue
        errors.extend(validate_entry(path, data, publishers))
        name = data.get("package", {}).get("name", path.stem)
        if name in seen_names:
            errors.append(f"{path.name}: duplicate package name '{name}'")
        seen_names[name] = path.name
        normalised = re.sub(r"[-_]", "", str(name))
        if normalised in seen_normalised and \
                seen_normalised[normalised] != name:
            errors.append(
                f"{path.name}: name '{name}' is confusable with "
                f"'{seen_normalised[normalised]}' (anti-typosquatting)")
        seen_normalised[normalised] = name
        entries.append(data)
    for entry in entries:
        owner = entry.get("package", {}).get("name", "?")
        for dep in entry.get("dependencies", {}):
            if dep not in seen_names:
                errors.append(
                    f"{owner}.toml: dependency '{dep}' is not in "
                    "the index (list it first)")
    if not entries and not errors:
        errors.append("index is empty")
    return entries, errors


def emit_json(entries, out_path, publishers=None):
    payload = {
        "schema": 2,
        "store": "Tork Store",
        # Additive in schema 2: sparse tree location relative to
        # this file, for single-package fetches. Older readers
        # ignore the unknown field.
        "sparse_index": "sparse/",
        "publishers": sorted(
            (publishers or {}).values(), key=lambda p: p["id"]),
        "packages": sorted(
            entries, key=lambda e: e["package"]["name"]),
    }
    Path(out_path).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


def main(argv):
    emit = emit_sparse = check_sparse = None
    args = list(argv)
    for flag in ("--emit-json", "--emit-sparse", "--check-sparse"):
        if flag in args:
            i = args.index(flag)
            value = args[i + 1]
            del args[i:i + 2]
            if flag == "--emit-json":
                emit = value
            elif flag == "--emit-sparse":
                emit_sparse = value
            else:
                check_sparse = value
    index_dir = args[0] if args else "index/packages"
    entries, errors = load_index(index_dir)
    publishers, _ = load_publishers(
        Path(index_dir).parent / "publishers")
    if check_sparse and not errors:
        errors = si.check_sparse(entries, publishers, check_sparse)
    if errors:
        for error in errors:
            print("ERROR:", error)
        print(f"index validation FAILED ({len(errors)} error(s))")
        return 1
    print(f"index OK: {len(entries)} package(s), "
          f"{len(publishers)} verified publisher(s)")
    if emit:
        emit_json(entries, emit, publishers)
        print("wrote", emit)
    if emit_sparse:
        written = si.write_sparse(entries, publishers, emit_sparse)
        print(f"wrote {len(written)} sparse file(s) under "
              f"{emit_sparse}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
