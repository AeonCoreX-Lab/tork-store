#!/usr/bin/env python3
"""Validate the Tork Store decentralised index.

One TOML entry per package under index/packages/<name>.toml.
The index is data only: packages live in their publishers' own
repositories (any git host) and artifacts are fetched from the
publisher's release hosting, verified against the SHA-256 pin in
the entry. This script is the automated check that runs on every
publish pull request; merging stays a maintainer decision.

Usage:
  validate_index.py [--emit-json PATH] [INDEX_DIR]
"""
import json
import re
import sys
import tomllib
from pathlib import Path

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
                "licence", "category", "tags", "homepage",
                "overview", "documentation", "logo", "author_url"}
SOURCE_KEYS = {"repository", "ref"}
COMPAT_KEYS = {"engine", "platforms"}
VERSION_KEYS = {"version", "distribution", "artifact_url", "sha256",
                "size_bytes", "notes", "released"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
POLICY_KEYS = {"never_default"}


def _check_keys(section, allowed, where, errors):
    for key in section:
        if key not in allowed:
            errors.append(f"{where}: unknown key '{key}'")


def _https(value):
    return isinstance(value, str) and value.startswith("https://")


def validate_entry(path, data):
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
    return errors


def load_index(index_dir):
    entries, errors = [], []
    seen_names, seen_normalised = {}, {}
    for path in sorted(Path(index_dir).glob("*.toml")):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # parse error is a validation error
            errors.append(f"{path.name}: TOML parse error: {exc}")
            continue
        errors.extend(validate_entry(path, data))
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


def emit_json(entries, out_path):
    payload = {
        "schema": 1,
        "store": "Tork Store",
        "packages": sorted(
            entries, key=lambda e: e["package"]["name"]),
    }
    Path(out_path).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


def main(argv):
    emit = None
    args = list(argv)
    if "--emit-json" in args:
        i = args.index("--emit-json")
        emit = args[i + 1]
        del args[i:i + 2]
    index_dir = args[0] if args else "index/packages"
    entries, errors = load_index(index_dir)
    if errors:
        for error in errors:
            print("ERROR:", error)
        print(f"index validation FAILED ({len(errors)} error(s))")
        return 1
    print(f"index OK: {len(entries)} package(s)")
    if emit:
        emit_json(entries, emit)
        print("wrote", emit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
