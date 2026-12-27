# tork publish — developer publishing tool

A dedicated, stdlib-only CLI (Ed25519 via OpenSSL) for publishing
plugins, assets, modules and templates to the Tork Store
decentralised index. No account, no server, no credentials:
publishing stays a pull request that CI validates and a
maintainer merges manually. Signing and publisher identity
registration are mandatory — see [`signing.md`](signing.md).

Get it from this repository: [`tools/tork_publish.py`](../tools/tork_publish.py)
(Python 3.11+). It reuses the same validator CI runs
([`tools/validate_index.py`](../tools/validate_index.py)), so a
local pass means the automated PR check will pass.

## Commands

### `keygen` + `publisher` — identity (one-time, mandatory)

```bash
python3 tools/tork_publish.py keygen
python3 tools/tork_publish.py publisher --id my_id \
  --name "My Name" --identity-url https://github.com/my_id
```

`keygen` creates your Ed25519 signing key
(`~/.config/tork/signing.key`, mode `0600`; never commit or share
it). `publisher` writes your identity record `my_id.toml` with a
self-signed identity proof; include it in your first publish PR
under `index/publishers/`. A maintainer verifies your identity
URL; `verified`/`official` trust levels are maintainer-granted.

### `init` — create and sign the index entry (manifest)

```bash
python3 tools/tork_publish.py init \
  --name my_plugin --title "My Plugin" --kind plugin \
  --description "One line, at most 240 characters." \
  --author "Your Name" --publisher my_id --licence MIT \
  --category gameplay \
  --tags gameplay,ai \
  --repository https://github.com/you/my_plugin --ref v1.0.0 \
  --version 1.0.0 --distribution source
```

Run it without flags in a terminal and it prompts instead.
The version is signed with your key (`--signing-key` or
`$TORK_SIGNING_KEY` to override the default path) and the
generated `<name>.toml` is validated before the command reports
success. Without a signing key, `init` refuses — unsigned entries
cannot merge. Restricted components add `--never-default`;
they are never enabled implicitly.

For a prebuilt release the checksum pin is computed from the
artifact file, never typed by hand:

```bash
python3 tools/tork_publish.py init ... \
  --distribution prebuilt \
  --artifact dist/my_plugin-1.0.0.tar.gz \
  --artifact-url https://github.com/you/my_plugin/releases/download/v1.0.0/my_plugin-1.0.0.tar.gz
```

### `checksum` — SHA-256 pin for an artifact

```bash
python3 tools/tork_publish.py checksum dist/my_plugin-1.0.0.tar.gz
# sha256 = "..."
# size_bytes = 123456
```

### `validate` — check one entry

```bash
python3 tools/tork_publish.py validate my_plugin.toml \
  --index index/packages   # publisher registry + signature
                           # verification + anti-typosquatting
```

### `pr` — prepare the publish pull request

```bash
python3 tools/tork_publish.py pr my_plugin.toml \
  --index-checkout ../tork-store \  # your fork clone
  --publisher-file my_id.toml      # first publish only
```

This copies the entry into `index/packages/`, validates the
whole index, regenerates the checked-in `index.json` and the
crates.io-style `sparse/` tree in your checkout (so CI freshness
checks pass), and prints the exact `git`/`gh` commands to open
the PR. The tool itself never pushes and never asks for a
token; you run those commands with your own account.

## Honest limits

- The tool prepares and validates; it does not publish. CI
  validation plus manual maintainer merge still decide.
- Integrity is the mandatory Ed25519 publisher signature plus
  the SHA-256 pin and maintainer review. Identity verification
  is maintainer review of a public identity URL plus
  key-possession proof — not government ID; no revocation list
  yet (see `signing.md`).
- Free/open packages only for now: no payments, no paid
  listings.
