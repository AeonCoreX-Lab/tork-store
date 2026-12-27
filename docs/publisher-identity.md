# Publisher identity

Every package in the Tork Store has a named, identity-verified
publisher, and every published version is signed with that
publisher's Ed25519 key. This is mandatory, not opt-in: an
unsigned version, a version signed by an unregistered key, or a
version whose signature does not verify cannot merge into the
index. The model follows the Spore registry's signing system,
with signing made compulsory here.

This page explains who a publisher is, how identity registration
and verification work, what the trust levels mean, and what to do
when a key is rotated, lost or compromised. The cryptographic
details (canonical payloads, validator behaviour) live in
[`signing.md`](https://github.com/AeonCoreX-Lab/tork-store/blob/main/docs/signing.md); the day-to-day commands live in
[`publish-tool.md`](https://github.com/AeonCoreX-Lab/tork-store/blob/main/docs/publish-tool.md).

## Who is a publisher?

A publisher is the person or organisation responsible for a
package: the one who signs its versions and answers for its
licence statement, source repository and checksum pins. A
publisher registers once, then can publish any number of
packages under the same identity.

Each publisher has one identity record in the index,
`index/publishers/<id>.toml`:

```toml
[publisher]
id = "your_id"
name = "Your Name"
identity_url = "https://github.com/your_id"
public_key = "ed25519:<64 lowercase hex>"
trust_level = "community"
identity_signature = "ed25519:<128 lowercase hex>"
```

| Field | Meaning |
| --- | --- |
| `id` | Short unique handle. Package entries reference it as `publisher = "your_id"`. Anti-typosquatting rules apply, so ids that impersonate an existing publisher are rejected. |
| `name` | Display name shown on the website next to your packages. |
| `identity_url` | A public https page that is plausibly you — usually the account that hosts your package source. A maintainer checks it at review. |
| `public_key` | Your Ed25519 public key. Only the public half is ever published. |
| `trust_level` | `community`, `verified` or `official` (see below). Never self-claimed. |
| `identity_signature` | Your private key signing the canonical publisher payload, proving you hold the private half of `public_key`, bound to your id, name and identity URL. |

## Registering (one-time)

You need Python 3.11+ and a checkout of this repository. No
account, token or server is involved; the tool never pushes and
never asks for credentials.

```bash
# 1. Create your signing key (once, keep it secret)
python3 tools/tork_publish.py keygen

# 2. Create your identity record
python3 tools/tork_publish.py publisher \
  --id your_id --name "Your Name" \
  --identity-url https://github.com/your_id
```

`keygen` writes the private key to `~/.config/tork/signing.key`
(mode `0600`) plus a `.pub` file with the public half. It
refuses to overwrite an existing key. **The private key is a
secret**: never commit it, never share it, never paste it into
an issue, a chat or a CI secret you do not control. Back it up
somewhere safe and offline if you can — losing it means rotating
(see below), and anyone who obtains it can sign as you until the
rotation merges.

`publisher` writes `your_id.toml`, ready to include in your
first publish pull request:

```bash
python3 tools/tork_publish.py pr \
  --entry index/packages/your_package.toml \
  --publisher-file your_id.toml
```

The exact flags are documented in
[`publish-tool.md`](https://github.com/AeonCoreX-Lab/tork-store/blob/main/docs/publish-tool.md) and the record format in
[`publisher-template.toml`](https://github.com/AeonCoreX-Lab/tork-store/blob/main/docs/publisher-template.toml).

## How verification works

Verification has two independent halves. Both must pass before
anything merges; there is no auto-merge.

### Cryptographic verification (automatic, every PR)

CI runs `tools/validate_index.py`, which checks, for every
publisher record and every package version:

- the `identity_signature` verifies against the registered
  `public_key` over the canonical publisher payload;
- every `[[versions]]` entry carries a `signature` that verifies
  against the publisher's registered key over the canonical
  entry payload (package name, version, publisher, repository,
  ref, distribution, artifact URL and SHA-256 pin);
- the `publisher` named by a package exists in
  `index/publishers/`.

All cryptography is OpenSSL's (via the `cryptography` package
when installed, else the `openssl` CLI); nothing is hand-rolled.
If no Ed25519 implementation is available, the validator fails
loud instead of accepting an unverified entry. Changing a signed
field after signing — a different repository, ref or checksum —
breaks verification in CI, so a merged entry cannot quietly be
pointed at different code.

### Human verification (maintainer review)

A maintainer reviews every registration and publish PR manually,
including:

- opening `identity_url` and checking the public identity there
  plausibly belongs to the publisher — for example, the same
  account that hosts the package source, with matching name or
  links;
- checking the package licence statement, source repository and
  checksum pins;
- watching for impersonation: ids, names and package names that
  mimic an existing publisher or package are rejected under the
  anti-typosquatting rules.

The website shows the result as a "Signed" badge with the
publisher's trust level on cards and package pages, and marks
each version's Ed25519 signature in the versions table. The
badge means the signature verified against the registered key
at index-validation time — it is only as strong as the gate
above.

## Trust levels

| Level | Who gets it | Meaning |
| --- | --- | --- |
| `community` | Everyone, by default at registration. | Identity record is self-signed and maintainer-checked; versions are signed. This is the normal level for independent publishers. |
| `verified` | Granted by a maintainer at review. | The maintainer has extra confidence in the identity — for example, a long-lived public account that clearly owns the source. |
| `official` | Granted by a maintainer; reserved for AeonCoreX's own packages. | Published by the TorkEngine project itself. |

Trust level is never self-claimed: a registration PR that asks
for `verified` or `official` without maintainer agreement is
merged as `community` or not at all. A higher level does not
skip any check — signatures, licence and checksum pins are
verified identically for every level.

## Signing versions

After registration, signing is automatic:
`tork_publish.py init --publisher your_id ...` signs the new
version with your key and writes the signature into the entry.
You never paste a signature by hand. Each new version of a
package is signed the same way, so the index always shows which
registered key approved that exact version, repository, ref and
checksum pin.

Signing complements the SHA-256 artifact pin; it does not
replace it. The signature proves *who* approved the pin, and
the Module Hub verifies the downloaded artifact against the pin
at install time and again on cache read.

## Key rotation, loss and compromise

- **Planned rotation:** generate a new key
  (`keygen --force`, or `--out` a new path), regenerate your
  identity record with `publisher`, re-sign the current version
  of each of your packages, and open one PR updating
  `index/publishers/your_id.toml` and those entries together, so
  the live index stays verifiable at every commit. A maintainer
  re-checks your identity URL before merging.
- **Lost key:** nobody can sign as the old key again, including
  you. Rotation is the recovery path: register the new key as
  above and explain the loss in the PR so the maintainer can
  re-verify your identity with extra care.
- **Compromised key:** treat it as lost, but faster. Open the
  rotation PR immediately and say the key is compromised, so
  review is prioritised. Until the rotation merges, anyone with
  the key could sign a malicious version — which is why merge is
  manual: a suspicious version PR from your id can be held while
  the rotation is reviewed.

There is no revocation list yet; rotation plus maintainer review
is the mechanism. Old versions remain verifiable against the key
that was registered when they were published, preserved in git
history.

## What identity verification is not

Honest limits, so nobody over-trusts the badge:

- It is maintainer review of a public identity URL plus
  cryptographic key-possession proof. It is **not** government
  ID, domain-control proof, or a transparency log.
- It proves a version was approved by whoever holds the
  registered key. It does not prove the package is safe,
  well-written or licence-clean beyond the maintainer's review.
- A compromised maintainer account or a merged malicious PR is
  out of scope of the signature system; manual merge and public
  git history are the mitigations.
- The editor Hub dock does not yet verify signatures at install
  time; verification happens at the index gate, and the checksum
  pin at install. Install-time signature verification in the
  Module Hub is future work, not claimed.

## FAQ

**Can I publish without registering?** No. Registration and
signing are mandatory; unsigned versions cannot merge.

**Can one publisher have several keys?** One identity record
holds one key. Teams that need separate signers should register
separate publisher ids, or rotate to a shared team key kept
under the team's own secret management.

**Can I change my name or identity URL?** Yes — both are part
of the signed identity payload, so regenerate the record with
`publisher` (same key) and open a PR. The maintainer re-checks
the new URL.

**What if my identity URL dies?** Update the record as above.
A record whose identity URL no longer resolves will be
questioned at your next publish PR.

**Does the store hold my private key?** No. The private key
never leaves your machine; the index only ever contains the
public key and signatures.
