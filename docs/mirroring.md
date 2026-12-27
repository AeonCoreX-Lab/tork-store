# Hosting a Tork Store mirror

The Tork Store has no store server. The whole registry is a git
repository of TOML entries — one per package in
`index/packages/`, one identity record per publisher in
`index/publishers/` — plus the generated `index.json` that the
website and the editor read. That means **anyone can host a
complete mirror**: fork the index, serve it, and point editors
at it. No permission, account or coordination with AeonCoreX is
needed, and a mirror is a real support contribution — it keeps
the registry reachable if the main host is down, slow or blocked
where you are.

This guide covers the three ways to host a mirror —
**centralised static hosting**, the **Tor network**, and
**Web3 / IPFS** — what each one does and does not give you, how
to keep a mirror in sync, and how users point the editor at it.

## What a mirror must serve

A mirror is useful if it serves, over https (or an equivalent
the editor can fetch):

- `index.json` — the generated registry the Tork Hub dock
  browses. This is the only file the editor strictly needs.
- `sparse/` — the generated crates.io-style sparse tree beside
  `index.json` (`sparse/config.json`, then one small JSON file
  per package at a path derived from its name, e.g.
  `sparse/to/rk/tork_vehicle.json`). With it, the editor fetches
  a single package's metadata instead of the whole registry.
  Optional: clients fall back to `index.json` when a mirror has
  no sparse tree, but serving it is free — the website build
  already copies both into `dist/`.
- Optionally the website (the Astro site in this repo builds to
  plain static files in `dist/`), so people can browse packages
  in a browser.
- Optionally the git repository itself, so publishers can open
  publish PRs against your mirror and other mirrors can sync
  from you.

Package artifacts are **not** part of the mirror: they stay on
each publisher's own hosting and are verified against the
SHA-256 pin in the index entry at install time. A mirror never
needs to store or serve package binaries, which is what makes
mirroring cheap.

Trust travels with the data, not the host. Every version in the
index is Ed25519-signed by its registered publisher and every
publisher record is self-signed (see
[`publisher-identity.md`](https://github.com/AeonCoreX-Lab/tork-store/blob/main/docs/publisher-identity.md)), so a mirror
cannot quietly alter an entry — changed signed fields fail
validation. What a mirror *can* do is serve a stale index, or
add/remove whole entries; users who care should prefer mirrors
they trust and check freshness (below).

## Option 1: centralised static hosting (simplest)

Fork this repository and deploy it like the official site does:
GitHub Pages is the reference setup (`.github/workflows/`
contains the validate and deploy workflows), but any static
host works — GitLab Pages, Codeberg Pages, Cloudflare Pages,
Netlify, or your own web server serving the built `dist/` plus
`index.json`.

```bash
git clone https://github.com/<you>/tork-store.git
cd tork-store
npm ci
npm run build          # static site in dist/
python3 tools/validate_index.py --emit-json index.json \
    --emit-sparse sparse
```

Serve `dist/` (the build copies `index.json` and `sparse/` into
it) and make sure `index.json` is reachable at a stable URL, for
example `https://<you>.github.io/tork-store/index.json`, with
`sparse/` beside it.

- **Pros:** fastest, simplest, free tiers exist, https and CDN
  included, the editor fetches it with no extra setup.
- **Cons:** one host, one jurisdiction, one account that can be
  suspended or blocked. A centralised mirror removes dependence
  on the *official* host, but is itself a single point of
  failure. Several independent centralised mirrors already help
  a lot; Tor/IPFS below remove the single host entirely.

## Option 2: Tor network (onion service)

Serve the same static files as a Tor onion service. Users reach
the mirror through Tor Browser, or any client configured with a
Tor SOCKS proxy, at a `.onion` address that does not reveal
where the server is and is hard to block or take down.

Sketch (details depend on your OS and Tor version):

```bash
# build as above, then serve dist/ + index.json on localhost
python3 -m http.server 8080 --directory dist
```

```text
# torrc
HiddenServiceDir /var/lib/tor/tork-store/
HiddenServicePort 80 127.0.0.1:8080
```

Tor generates your `.onion` address in
`/var/lib/tor/tork-store/hostname`. Publish that address where
your users will find it, and keep the service synced (below).

- **Pros:** host location hidden, censorship- and
  takedown-resistant, no domain or hosting account, works from
  a home machine or a cheap VPS.
- **Cons:** slower; discoverability is manual (an onion address
  is not searchable, you must share it); the machine must stay
  online; and the editor's HTTP fetch does not speak Tor by
  itself — editor users need a system-wide Tor proxy/VPN setup,
  or use the onion mirror for browsing and a clearnet/IPFS URL
  for the editor. Do not claim editor support you have not
  tested.

## Option 3: Web3 / IPFS (content-addressed)

Publish the built site and `index.json` to IPFS. Content is
addressed by its hash (CID), so any IPFS node that has the
content can serve it, and the content cannot be altered without
changing the address — a natural fit for a signed, static
index.

```bash
npm run build
python3 tools/validate_index.py --emit-json index.json
ipfs add -r dist index.json     # note the CID it prints
```

Then either:

- share the CID; users fetch it through their own IPFS node or
  a public gateway, e.g. `https://<gateway>/ipfs/<CID>/index.json`
  (a gateway URL is plain https, so the editor can use it as
  the index URL today), or
- publish under IPNS so the address stays stable while the
  content updates: `ipfs name publish <CID>`, giving
  `https://<gateway>/ipns/<name>/index.json`.

Pin the content on at least one always-on node (your own, or a
pinning service) — unpinned content disappears when the last
node holding it goes offline. Re-publish and re-pin on every
sync, and update the IPNS record if you use one.

- **Pros:** no single host, content integrity is built into the
  address, anyone can re-pin and help keep it alive, gateway
  URLs work with the editor as-is.
- **Cons:** availability depends on pinning; gateways are
  themselves centralised (a gateway can refuse or be blocked,
  even though the content survives elsewhere); IPNS updates can
  be slow to propagate; discoverability is manual, like Tor.
  "Web3" here means content addressing only — there is no
  token, chain or payment involved, and none is needed.

### Which should you choose?

| | Centralised host | Tor onion | IPFS |
| --- | --- | --- | --- |
| Setup effort | Lowest | Medium | Medium |
| Speed | Fastest | Slowest | Gateway-dependent |
| Single point of failure | Yes (your host) | No host to seize, but your machine must stay up | No, if pinned by several nodes |
| Censorship resistance | Low | High | High for content, low per gateway |
| Editor can fetch directly | Yes | Only via system Tor proxy | Yes, via https gateway |
| Cost | Often free | A machine + bandwidth | A node/pinning, often free tier |

They compose: the strongest setup is a centralised mirror for
speed, plus the same content pinned on IPFS and served over
Tor, all synced from the same fork. Each additional independent
mirror — of any kind — makes the registry harder to knock
offline.

## Keeping a mirror in sync

A mirror is only as good as its freshness. Sync from upstream
on a schedule (hourly is plenty; daily is acceptable if you say
so):

```bash
git remote add upstream https://github.com/AeonCoreX-Lab/tork-store.git
git fetch upstream
git merge upstream/main        # or rebase your fork on it
python3 tools/validate_index.py
python3 tools/validate_index.py --emit-json index.json
npm ci && npm run build
# then redeploy / re-pin / update IPNS, per your hosting option
```

Rules that keep a mirror trustworthy:

- **Validate before serving.** Never publish an index that
  `tools/validate_index.py` rejects; CI on your fork runs the
  same check on every push if you keep the workflows enabled.
- **Do not edit signed entries.** Adding your own extra packages
  is your right as a fork, but then you are running a *curated
  registry*, not a mirror — say so clearly, keep publisher
  signature rules intact, and never alter an existing entry's
  signed fields.
- **State your sync cadence** on the mirror's front page, so
  users know how stale it can be.
- **Keep the licence and attribution.** Index data and site are
  MIT (see `LICENSE`); each package keeps its own licence.

## Pointing the editor at a mirror

In TorkEngine, set the project setting `tork/store_index_url`
to the mirror's `index.json` URL, for example:

```text
https://<you>.github.io/tork-store/index.json
https://<gateway>/ipfs/<CID>/index.json
```

The Tork Hub dock then browses your mirror instead of the
official index, next to the Godot Asset Library as usual.
Removing the setting returns to the official index. An
organisation can ship this setting in its project template so
every developer uses the organisation's mirror — including a
fully internal one on a LAN, which works the same way as long
as the URL is reachable from developer machines.

## Running a private/internal registry

The same recipe serves a studio that wants only its own
approved packages: fork, delete or keep entries as policy
dictates, host `index.json` internally, and set
`tork/store_index_url` in the project template. Publisher
identity and signing rules still apply inside the fork, so
internal packages get the same signature gate. Be clear with
your users that it is a curated registry, not the public store.

## Honest limits

- A mirror guarantees availability, not honesty: it can serve a
  stale index or omit entries. Signatures stop *alteration* of
  signed fields; freshness and completeness are why independent
  mirrors and a public git history matter.
- Tor and IPFS availability depend on machines staying online
  and content staying pinned; neither is magic permanence.
- The editor fetches plain https URLs. Onion addresses need a
  system Tor proxy; IPFS needs a gateway URL (or a local node
  exposing one). Native Tor/IPFS fetching in the editor is not
  implemented and not claimed.
- Download statistics are not collected by the official store
  and mirrors should not invent them.
