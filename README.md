# Tork Store

The decentralised plugin and asset store for
[TorkEngine](https://github.com/AeonCoreX-Lab/TorkEngine) —
capability without mandatory complexity, applied to distribution:
developers download only the plugins, assets and modules their
game actually uses.

**Browse:** https://aeoncorex-lab.github.io/tork-store/
**Engine:** https://aeoncorex-lab.github.io/torkengine-website/

## How it works

There is no store server and no central package hosting.

- This repository is only an **index**: one TOML entry per package
  in [`index/packages/`](index/packages/), plus the generated
  [`index.json`](index.json) the website and the editor read.
- Every package lives in its publisher's own repository, on **any
  git host**. Prebuilt artifacts are served from the publisher's
  own release hosting and verified against the SHA-256 pin in the
  index entry before they enter a project's offline cache
  (Tork Module Hub, `tork.lock`).
- Publishing is a pull request adding one entry file. CI validates
  the entry automatically; a maintainer reviews and merges
  manually. There is **no auto-merge**.
- The editor's **Tork Hub** dock reads this index next to the
  Godot Asset Library, so Tork packages and Godot assets are both
  one click away. Godot plugins keep working through the upstream
  asset library; Tork modules resolve through the Hub.
- Anyone can mirror or fork the index; the editor index URL is a
  project setting (`tork/store_index_url`).
- Every package gets a dedicated page on the website
  (`/packages/<name>/`) with overview, documentation links,
  version history, dependencies and install instructions, all
  generated from its index entry.

## Publish a package

See [CONTRIBUTING.md](CONTRIBUTING.md). In short: host your
package anywhere, add `index/packages/<name>.toml`, open a PR,
pass the automated check, get maintainer approval. The
dedicated developer tool
[`tools/tork_publish.py`](tools/tork_publish.py) (`tork publish`)
creates the entry manifest, computes the checksum pin,
validates against the index and prepares the PR —
see [`docs/publish-tool.md`](docs/publish-tool.md).

## Honest limits

- Free/open packages only for now: no payments, no paid listings.
- Integrity is the SHA-256 pin plus maintainer review; publisher
  signatures are not implemented yet.
- The editor dock browses the index; installing is done by the
  Module Hub tooling with checksum verification, not by the dock
  itself yet.
- Restricted components (FleX/XeSS class) may be listed only with
  `never_default = true` and are never enabled implicitly.

## Licence

Index data and this site: MIT, Copyright (c) 2026 AeonCoreX.
Each listed package keeps its own licence, stated in its entry.

Built by AeonCoreX. TorkEngine is based on the Godot Engine
(MIT); this store is not affiliated with the Godot project.
