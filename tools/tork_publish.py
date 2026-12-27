#!/usr/bin/env python3
"""tork publish — dedicated publishing tool for Tork Store developers.

Stdlib only (Ed25519 via OpenSSL), no account, no server. Commands:

  keygen    create your Ed25519 signing key (one-time)
  publisher create your publisher identity record (one-time;
            identity verification is mandatory in the Tork Store)
  init      create a signed store index entry from flags or prompts
  checksum  print SHA-256 + size of a prebuilt artifact file
  validate  validate one entry, optionally against an existing index
            (with --index, signatures verify cryptographically)
  pr        copy a validated entry (and publisher record) into a
            local index checkout and print the exact git/gh commands
            to open the publish PR

Signing is mandatory: every version is signed by its publisher's
registered key, and the validator verifies it before merge.
Publishing stays a pull request: CI validates, a maintainer merges
manually. This tool never pushes and never asks for credentials;
your private signing key never leaves your machine.

Usage:
  tork_publish.py keygen
  tork_publish.py publisher --id my_id --name "My Name" \\
      --identity-url https://github.com/my_id
  tork_publish.py init --name my_plugin --publisher my_id ...
  tork_publish.py checksum dist/my_plugin-1.0.0.tar.gz
  tork_publish.py validate my_plugin.toml --index index/packages
  tork_publish.py pr my_plugin.toml --index-checkout ../tork-store
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tork_signing as ts  # noqa: E402
import sparse_index as si  # noqa: E402
import validate_index as vi  # noqa: E402

DEFAULT_KEY = "~/.config/tork/signing.key"

DEFAULT_PLATFORMS = ["linux-x86_64", "windows-x86_64", "android-arm64"]


def sha256_file(path):
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _toml_str(value):
    return json.dumps(str(value), ensure_ascii=False)


def _toml_list(values):
    return "[" + ", ".join(_toml_str(v) for v in values) + "]"


def render_entry(fields):
    lines = [
        "[package]",
        f"name = {_toml_str(fields['name'])}",
        f"title = {_toml_str(fields['title'])}",
        f"kind = {_toml_str(fields['kind'])}",
        f"description = {_toml_str(fields['description'])}",
        f"author = {_toml_str(fields['author'])}",
        f"publisher = {_toml_str(fields['publisher'])}",
        f"licence = {_toml_str(fields['licence'])}",
        f"category = {_toml_str(fields['category'])}",
        f"tags = {_toml_list(fields['tags'])}",
    ]
    if fields.get("logo"):
        lines.append(f"logo = {_toml_str(fields['logo'])}")
    if fields.get("author_url"):
        lines.append(f"author_url = {_toml_str(fields['author_url'])}")
    if fields.get("homepage"):
        lines.append(f"homepage = {_toml_str(fields['homepage'])}")
    if fields.get("overview"):
        lines.append(f"overview = {_toml_str(fields['overview'])}")
    if fields.get("documentation"):
        lines.append(
            f"documentation = {_toml_str(fields['documentation'])}")
    lines += [
        "",
        "[source]",
        f"repository = {_toml_str(fields['repository'])}",
        f"ref = {_toml_str(fields['ref'])}",
        "",
        "[compatibility]",
        f"engine = {_toml_str(fields['engine'])}",
        f"platforms = {_toml_list(fields['platforms'])}",
        "",
    ]
    if fields.get("dependencies"):
        lines.append("[dependencies]")
        for dep, req in fields["dependencies"]:
            lines.append(f"{dep} = {_toml_str(req)}")
        lines.append("")
    lines += [
        "[policy]",
        f"never_default = {str(fields['never_default']).lower()}",
        "",
        "[[versions]]",
        f"version = {_toml_str(fields['version'])}",
        f"distribution = {_toml_str(fields['distribution'])}",
    ]
    if fields["distribution"] == "prebuilt":
        lines += [
            f"artifact_url = {_toml_str(fields['artifact_url'])}",
            f"sha256 = {_toml_str(fields['sha256'])}",
            f"size_bytes = {fields['size_bytes']}",
        ]
    if fields.get("notes"):
        lines.append(f"notes = {_toml_str(fields['notes'])}")
    lines.append(f"signature = {_toml_str(fields['signature'])}")
    return "\n".join(lines) + "\n"


def signing_key_path(args):
    path = Path(getattr(args, "signing_key", None)
                or os.environ.get("TORK_SIGNING_KEY")
                or DEFAULT_KEY).expanduser()
    if not path.exists():
        raise SystemExit(
            f"signing key {path} not found — signing is mandatory. "
            "Run `tork_publish.py keygen` once, then register your "
            "publisher identity with `tork_publish.py publisher`.")
    return path


def cmd_keygen(args):
    path = Path(args.out or DEFAULT_KEY).expanduser()
    public = ts.keygen(path, force=args.force)
    print(f"private key: {path} (mode 0600)")
    print(f"public key:  {public}")
    print(f"fingerprint: {ts.fingerprint(public)}")
    print("The private key is a secret: never commit it, never share "
          "it, back it up somewhere safe. Next: "
          "`tork_publish.py publisher --id <your-id> ...`")
    return 0


def cmd_publisher(args):
    key = signing_key_path(args)
    public = ts.public_key_of(key)
    pid = _prompt("--id (lowercase slug)", args.id)
    name = _prompt("--name (display name)", args.name)
    identity_url = _prompt(
        "--identity-url (https public identity, e.g. git-host page)",
        args.identity_url)
    signature = ts.sign(
        ts.publisher_payload(pid, name, identity_url, public), key)
    text = "\n".join([
        "# Publisher identity record. Identity verification is",
        "# mandatory: a maintainer checks identity_url at review,",
        "# and identity_signature proves you hold the private half",
        "# of public_key. See docs/signing.md.",
        "[publisher]",
        f"id = {_toml_str(pid)}",
        f"name = {_toml_str(name)}",
        f"identity_url = {_toml_str(identity_url)}",
        f"public_key = {_toml_str(public)}",
        f"trust_level = {_toml_str(args.trust_level)}",
        f"identity_signature = {_toml_str(signature)}",
    ]) + "\n"
    out = Path(args.out) if args.out else Path(f"{pid}.toml")
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists; pass --force to overwrite")
    out.write_text(text, encoding="utf-8")
    errors = vi.validate_publisher(
        out, tomllib.loads(text))
    if errors:
        for error in errors:
            print("ERROR:", error)
        print(f"wrote {out} but it does NOT validate yet")
        return 1
    print(f"wrote {out} — identity record validates OK "
          f"(fingerprint {ts.fingerprint(public)})")
    if args.trust_level != "community":
        print("note: official/verified trust levels are "
              "maintainer-granted at review; expect a downgrade to "
              "community unless the maintainer agrees.")
    print("next: include it in your publish PR under "
          "index/publishers/ (tork_publish.py pr --publisher-file)")
    return 0


def _prompt(label, current, required=True):
    if current:
        return current
    if not sys.stdin.isatty():
        if required:
            raise SystemExit(f"missing required option: {label} "
                             "(pass it as a flag in non-interactive use)")
        return ""
    value = input(f"{label}: ").strip()
    if required and not value:
        raise SystemExit(f"{label} is required")
    return value


def cmd_init(args):
    fields = {
        "name": _prompt("--name (lowercase slug)", args.name),
        "title": _prompt("--title", args.title),
        "kind": args.kind,
        "description": _prompt("--description (max 240 chars)",
                               args.description),
        "author": _prompt("--author", args.author),
        "publisher": _prompt(
            "--publisher (your registered publisher id)",
            getattr(args, "publisher", None)),
        "licence": _prompt("--licence (real licence, mandatory)",
                           args.licence),
        "category": _prompt("--category", args.category),
        "tags": [t.strip() for t in (args.tags or "").split(",")
                 if t.strip()],
        "homepage": args.homepage or "",
        "logo": getattr(args, "logo", "") or "",
        "author_url": getattr(args, "author_url", "") or "",
        "overview": getattr(args, "overview", "") or "",
        "documentation": getattr(args, "documentation", "") or "",
        "dependencies": [tuple(d.split("=", 1)) if "=" in d
                         else (d, ">=0.0.0")
                         for d in (getattr(args, "dependency", None) or [])],
        "repository": _prompt("--repository (https git URL, any host)",
                              args.repository),
        "ref": _prompt("--ref (tag or commit)", args.ref),
        "engine": args.engine,
        "platforms": [p.strip() for p in args.platforms.split(",")
                      if p.strip()] if args.platforms
                     else list(DEFAULT_PLATFORMS),
        "never_default": args.never_default,
        "version": _prompt("--version (semver)", args.version),
        "distribution": args.distribution,
        "notes": args.notes or "",
    }
    if fields["distribution"] == "prebuilt":
        if not args.artifact:
            raise SystemExit("prebuilt needs --artifact FILE so the "
                             "checksum pin is computed, not typed")
        if not args.artifact_url:
            raise SystemExit("prebuilt needs --artifact-url https://... "
                             "(where the artifact is hosted)")
        digest, size = sha256_file(args.artifact)
        fields.update(artifact_url=args.artifact_url, sha256=digest,
                      size_bytes=size)
        print(f"artifact sha256 {digest} ({size} bytes)")
    key = signing_key_path(args)
    payload = ts.entry_payload(
        fields["name"], fields["version"], fields["publisher"],
        fields["repository"], fields["ref"], fields["distribution"],
        fields.get("artifact_url", ""), fields.get("sha256", ""))
    fields["signature"] = ts.sign(payload, key)
    if ts.verify(payload, fields["signature"],
                 ts.public_key_of(key)) is not True:
        raise SystemExit("signature self-check failed; entry not "
                         "written")
    print(f"signed by publisher '{fields['publisher']}' "
          f"(key fingerprint "
          f"{ts.fingerprint(ts.public_key_of(key))})")
    text = render_entry(fields)
    out = Path(args.out) if args.out else Path(f"{fields['name']}.toml")
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists; pass --force to overwrite")
    out.write_text(text, encoding="utf-8")
    errors = validate_entry_file(out)
    if errors:
        for error in errors:
            print("ERROR:", error)
        print(f"wrote {out} but it does NOT validate yet")
        return 1
    print(f"wrote {out} — validates OK")
    print("next: tork_publish.py pr "
          f"{out} --index-checkout <your tork-store fork>")
    return 0


def cmd_checksum(args):
    digest, size = sha256_file(args.file)
    if args.json:
        print(json.dumps({"file": args.file, "sha256": digest,
                          "size_bytes": size}))
    else:
        print(f"sha256 = \"{digest}\"")
        print(f"size_bytes = {size}")
    return 0


def validate_entry_file(path, index_dir=None):
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"{path.name}: TOML parse error: {exc}"]
    publishers = None
    if index_dir:
        # Full check: publisher must be registered and the version
        # signature must verify against their key.
        publishers, pub_errors = vi.load_publishers(
            Path(index_dir).parent / "publishers")
        if pub_errors:
            return pub_errors
    errors = vi.validate_entry(path, data, publishers)
    if index_dir:
        name = data.get("package", {}).get("name", "")
        normalised = re.sub(r"[-_]", "", str(name))
        for other in sorted(Path(index_dir).glob("*.toml")):
            if other.stem == name:
                continue  # updating own entry is a normal PR
            if re.sub(r"[-_]", "", other.stem) == normalised:
                errors.append(
                    f"{path.name}: name '{name}' is confusable with "
                    f"'{other.stem}' (anti-typosquatting)")
    return errors


def cmd_validate(args):
    errors = validate_entry_file(args.entry, args.index)
    if errors:
        for error in errors:
            print("ERROR:", error)
        print("validation FAILED")
        return 1
    print(f"{args.entry}: valid")
    return 0


def cmd_pr(args):
    entry = Path(args.entry)
    checkout = Path(args.index_checkout)
    packages = checkout / "index" / "packages"
    if not packages.is_dir():
        raise SystemExit(f"{packages} not found — --index-checkout must "
                         "be a clone/fork of the tork-store index repo")
    added = [f"index/packages/{entry.name}"]
    publisher_file = getattr(args, "publisher_file", None)
    if publisher_file:
        # Copy the identity record first so signature verification
        # against the registry can run on a first publish.
        publishers_dir = checkout / "index" / "publishers"
        publishers_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(publisher_file,
                        publishers_dir / Path(publisher_file).name)
        added.append(
            f"index/publishers/{Path(publisher_file).name}")
    errors = validate_entry_file(entry, packages)
    if errors:
        for error in errors:
            print("ERROR:", error)
        print("fix the entry first; entry not copied")
        return 1
    dest = packages / entry.name
    action = "update" if dest.exists() else "add"
    shutil.copyfile(entry, dest)
    entries, index_errors = vi.load_index(packages)
    if index_errors:
        for error in index_errors:
            print("ERROR:", error)
        print("whole-index validation FAILED after copy; entry left "
              f"at {dest} for inspection")
        return 1
    # Regenerate the checked-in generated files so the PR is
    # self-contained and CI freshness checks pass: the full
    # index.json plus the crates.io-style sparse/ tree.
    publishers, _ = vi.load_publishers(
        checkout / "index" / "publishers")
    vi.emit_json(entries, checkout / "index.json", publishers)
    si.write_sparse(entries, publishers, checkout / "sparse")
    added += ["index.json", "sparse"]
    name = entry.stem
    branch = args.branch or f"publish-{name}"
    print(f"{action} {dest} — whole index validates OK")
    print("\nOpen the publish PR from your fork:")
    print(f"  cd {checkout}")
    print(f"  git checkout -b {branch}")
    print(f"  git add {' '.join(added)}")
    print(f"  git commit -m \"Publish {name} to the Tork Store index\"")
    print(f"  git push origin {branch}")
    print("  gh pr create --repo AeonCoreX-Lab/tork-store "
          f"--title \"Publish {name}\" "
          "--body \"Licence, source, checksum pins and publisher "
          "signature stated in the entry; validated with tork "
          "publish.\"")
    print("\nCI validates automatically; a maintainer reviews and "
          "merges manually. There is no auto-merge.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="tork publish",
        description="Publish a plugin/asset/module to the Tork Store "
                    "decentralised index.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("keygen", help="create your Ed25519 signing "
                       "key (one-time; signing is mandatory)")
    p.add_argument("--out", help=f"private key path "
                   f"(default {DEFAULT_KEY})")
    p.add_argument("--force", action="store_true",
                   help="replace an existing key (key rotation)")
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("publisher", help="create your publisher "
                       "identity record (one-time, mandatory)")
    p.add_argument("--id", help="publisher id (lowercase slug)")
    p.add_argument("--name", help="display name")
    p.add_argument("--identity-url",
                   help="https public identity a maintainer verifies")
    p.add_argument("--trust-level", default="community",
                   choices=sorted(vi.TRUST_LEVELS),
                   help="official/verified are maintainer-granted")
    p.add_argument("--signing-key",
                   help=f"private key path (default {DEFAULT_KEY} "
                        "or $TORK_SIGNING_KEY)")
    p.add_argument("--out"); p.add_argument("--force",
                                            action="store_true")
    p.set_defaults(func=cmd_publisher)

    p = sub.add_parser("init", help="create a signed index entry "
                       "manifest")
    p.add_argument("--name"); p.add_argument("--title")
    p.add_argument("--kind", default="plugin",
                   choices=sorted(vi.KINDS))
    p.add_argument("--description"); p.add_argument("--author")
    p.add_argument("--publisher",
                   help="your registered publisher id (mandatory)")
    p.add_argument("--signing-key",
                   help=f"private key path (default {DEFAULT_KEY} "
                        "or $TORK_SIGNING_KEY)")
    p.add_argument("--licence"); p.add_argument("--category")
    p.add_argument("--tags", help="comma-separated slugs")
    p.add_argument("--homepage")
    p.add_argument("--logo",
                   help="https URL of the package/developer logo image "
                        "(png/jpg/webp/svg), shown on the card and page")
    p.add_argument("--author-url",
                   help="https developer profile/website URL, linked "
                        "from the author name")
    p.add_argument("--overview",
                   help="long overview for the package page "
                        "(max 2000 chars)")
    p.add_argument("--documentation",
                   help="https documentation URL for the package page")
    p.add_argument("--dependency", action="append",
                   help="name=requirement, repeatable; the dependency "
                        "must itself be listed in the index")
    p.add_argument("--repository"); p.add_argument("--ref")
    p.add_argument("--engine", default="0.1.x")
    p.add_argument("--platforms",
                   help="comma-separated, e.g. linux-x86_64,android-arm64")
    p.add_argument("--never-default", action="store_true",
                   help="restricted component: never enabled implicitly")
    p.add_argument("--version")
    p.add_argument("--distribution", default="source",
                   choices=sorted(vi.DISTRIBUTIONS))
    p.add_argument("--artifact", help="prebuilt artifact file "
                   "(checksum computed from it)")
    p.add_argument("--artifact-url", help="https URL of the artifact")
    p.add_argument("--notes")
    p.add_argument("--out"); p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("checksum", help="SHA-256 + size of an artifact")
    p.add_argument("file"); p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checksum)

    p = sub.add_parser("validate", help="validate one entry")
    p.add_argument("entry")
    p.add_argument("--index", help="existing index/packages dir for "
                   "anti-typosquatting check")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("pr", help="prepare a publish PR in a local "
                       "index checkout")
    p.add_argument("entry")
    p.add_argument("--index-checkout", required=True)
    p.add_argument("--publisher-file",
                   help="your publisher identity record, copied into "
                        "index/publishers/ (first publish)")
    p.add_argument("--branch")
    p.set_defaults(func=cmd_pr)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
