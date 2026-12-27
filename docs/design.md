# Tork Store design

## Principle

Capability without mandatory complexity. The engine base stays
light; genre capability arrives as optional modules, plugins and
assets. Distribution must not reintroduce a heavyweight centre:
no store server, no mandatory account, no central artifact
hosting.

## Layers

```text
Publisher repo (any git host)      artifacts on publisher hosting
        |                                    |
        v                                    v
Tork Store index (this repo)  -->  index.json (generated, checked in)
        |                          + sparse/ (generated, checked in)
        |                                    |
        +--> Website (Astro + React, static, GitHub Pages;
        |    dedicated /packages/<name>/ page per package:
        |    overview, documentation, logo, author_url, versions, dependencies,
        |    install — generated from the index entry)
        +--> Editor Tork Hub dock (browse next to Godot Asset Library)
        +--> Module Hub resolver -> tork.lock -> verified download
             -> content-addressed offline cache -> export (enabled only)
```

## Trust model

- Automated check on every PR: schema, licence presence,
  checksum pins, platform/engine compatibility fields,
  anti-typosquatting name rules (`tools/validate_index.py`).
- **Mandatory publisher identity + Ed25519 signing** (Spore-model,
  but not opt-in): publishers register an identity record
  (`index/publishers/<id>.toml`) with a public key and self-signed
  identity proof; every version is signed by that key over the
  canonical entry payload. The validator verifies both
  cryptographically; unsigned versions cannot merge. Trust levels
  (`community` default; `verified`/`official` maintainer-granted)
  show as website badges. See `docs/signing.md`.
- Maintainer manual approval before merge, including checking the
  publisher's identity URL; no auto-merge.
- Install-time integrity: SHA-256 pin from the index, re-verified
  on cache read by the Module Hub.
- Not yet: transparency log, revocation list, install-time
  signature verification in the editor dock, paid listings,
  download statistics. None are claimed.

## Sparse index (single-package fetch)

Beside the full `index.json` (schema 2, kept for compatibility —
the website build and older editors read it), the index generates
a crates.io-style sparse tree (`tools/sparse_index.py`), checked
in and freshness-checked in CI like `index.json`:

```text
sparse/config.json               discovery + layout rules
sparse/1/a.json                  1-character name
sparse/2/ab.json                 2-character name
sparse/3/a/abc.json              3-character name
sparse/to/rk/tork_vehicle.json   4+ chars: first2/next2/name
```

The editor / Module Hub derives the sparse base from the
`tork/store_index_url` setting (same directory as `index.json`)
and fetches one package's metadata with a single small GET
instead of downloading the whole registry — this is what keeps
lookups instant if the store grows to thousands of packages.
Each sparse file is self-contained (full entry + publisher
identity record), so the mandatory Ed25519 version signature
verifies from that one file. Two deliberate differences from
crates.io: files carry a `.json` suffix so plain static hosting
serves a JSON content type without a CDN rule, and there is no
download-count/API endpoint because there is no server. Clients
fall back to the full `index.json` when a mirror has no sparse
tree, so old mirrors keep working.

Studied against the crates.io source (rust-lang/crates.io,
MIT/Apache-2.0; ideas only, no code copied): their path rule is
`relative_index_file` in `crates/crates_io_index` (lowercase
name, same 1/2/3/first2-next2 sharding), each file is JSON-lines
(one line per version, with a per-entry schema version `v` so old
clients can ignore newer entries), `config.json` tells cargo
where downloads and the API live, and a background job
(`SyncToSparseIndex`) rewrites one crate's file in object storage
on publish/yank and purges the CDN. The parts we deliberately do
not copy: the server/database/CDN machinery behind it (our index
is generated files in git, freshness-checked in CI), JSON-lines
(our entry is one JSON document, since versions live inside the
entry), and yank/download counting (no server to count with).
One idea worth adopting later if the entry format ever changes:
the per-entry schema version, so older editors can skip entries
they do not understand instead of failing.

## Relationship to Godot's Asset Library

TorkEngine keeps upstream compatibility, so Godot plugins and
assets remain available through Godot's own library. The Tork
Store covers what the upstream library cannot: Tork modules/Gems
with Hub manifests, lockfiles and prebuilt backend packs, plus
plugins and assets published for TorkEngine. The editor presents
both side by side; neither replaces the other.

## Mirroring

The index is a git repository plus generated JSON (`index.json`
and the `sparse/` tree). Forking it is a
complete mirror; the editor reads `tork/store_index_url`, so a
project or organisation can point at its own mirror without
engine changes. Centralised static hosting, Tor onion services
and IPFS are all supported mirror transports — see
[`mirroring.md`](mirroring.md). Publisher identity and trust
levels are documented in
[`publisher-identity.md`](publisher-identity.md).
