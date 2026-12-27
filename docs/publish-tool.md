# tork publish — developer publishing tool

A dedicated, stdlib-only CLI for publishing plugins, assets,
modules and templates to the Tork Store decentralised index.
No account, no server, no credentials: publishing stays a pull
request that CI validates and a maintainer merges manually.

Get it from this repository: [`tools/tork_publish.py`](../tools/tork_publish.py)
(Python 3.11+). It reuses the same validator CI runs
([`tools/validate_index.py`](../tools/validate_index.py)), so a
local pass means the automated PR check will pass.

## Commands

### `init` — create the index entry (manifest)

```bash
python3 tools/tork_publish.py init \
  --name my_plugin --title "My Plugin" --kind plugin \
  --description "One line, at most 240 characters." \
  --author "Your Name" --licence MIT --category gameplay \
  --tags gameplay,ai \
  --repository https://github.com/you/my_plugin --ref v1.0.0 \
  --version 1.0.0 --distribution source
```

Run it without flags in a terminal and it prompts instead.
The generated `<name>.toml` is validated before the command
reports success. Restricted components add `--never-default`;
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
  --index index/packages   # also anti-typosquatting vs the index
```

### `pr` — prepare the publish pull request

```bash
python3 tools/tork_publish.py pr my_plugin.toml \
  --index-checkout ../tork-store   # your fork clone
```

This copies the entry into `index/packages/`, validates the
whole index, and prints the exact `git`/`gh` commands to open
the PR. The tool itself never pushes and never asks for a
token; you run those commands with your own account.

## Honest limits

- The tool prepares and validates; it does not publish. CI
  validation plus manual maintainer merge still decide.
- Integrity is the SHA-256 pin plus maintainer review;
  publisher signatures are not implemented yet.
- Free/open packages only for now: no payments, no paid
  listings.
