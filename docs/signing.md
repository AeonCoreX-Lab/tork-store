# Signing and publisher identity (mandatory)

Every Tork Store package version is signed, and every publisher is
identity-verified. This is modelled on the Spore registry's
Ed25519 signature system with one deliberate difference: in Spore
signing is opt-in per publisher; in the Tork Store it is
**mandatory** — an unsigned version, or a version whose signature
does not verify, cannot merge.

All cryptography is OpenSSL's (via the `cryptography` package when
installed, else the `openssl` CLI). Nothing is hand-rolled. If no
Ed25519 implementation is available, the validator fails loud
instead of accepting an unverified entry.

## Publisher identity registration (one-time)

```bash
python3 tools/tork_publish.py keygen
python3 tools/tork_publish.py publisher \
  --id your_id --name "Your Name" \
  --identity-url https://github.com/your_id
```

`keygen` writes your private key to `~/.config/tork/signing.key`
(mode `0600`) plus a `.pub` file with the public half. **The
private key is a secret**: never commit it, never share it, never
paste it anywhere. Back it up somewhere safe.

`publisher` writes `your_id.toml`, your identity record for
`index/publishers/your_id.toml`:

```toml
[publisher]
id = "your_id"
name = "Your Name"
identity_url = "https://github.com/your_id"
public_key = "ed25519:<64 lowercase hex>"
trust_level = "community"
identity_signature = "ed25519:<128 lowercase hex>"
```

Identity verification has two halves:

- **Cryptographic**: `identity_signature` signs the canonical
  publisher payload (below) with your private key, proving you
  hold the private half of the registered `public_key`, bound to
  your id, name and identity URL. The validator verifies it on
  every PR.
- **Human**: a maintainer checks `identity_url` at review — that
  the public identity there plausibly belongs to the publisher
  (for example, the same account that hosts the package source).
  `trust_level` is `community` by default; `verified` and
  `official` are maintainer-granted at review, never self-claimed.

Include the record in your first publish PR
(`tork_publish.py pr ... --publisher-file your_id.toml`).

## Signing a version

`tork_publish.py init --publisher your_id ...` signs the version
automatically and writes the signature into the entry:

```toml
[package]
# ...
publisher = "your_id"

[[versions]]
version = "1.0.0"
# ...
signature = "ed25519:<128 lowercase hex>"
```

The signature covers the canonical entry payload (version 1),
exactly these newline-terminated lines:

```text
tork-entry-v1
name=<package name>
version=<version>
publisher=<publisher id>
repository=<source repository URL>
ref=<source ref>
distribution=<source|prebuilt|builtin>
artifact_url=<https artifact URL, empty unless prebuilt>
sha256=<artifact SHA-256 pin, empty unless prebuilt>
```

So a signature binds the publisher's registered key to that exact
name, version, repository, ref, distribution and checksum pin.
Changing any of them afterwards breaks verification in CI.

The identity payload is likewise canonical:

```text
tork-publisher-v1
id=<publisher id>
name=<display name>
identity_url=<https identity URL>
public_key=ed25519:<64 lowercase hex>
```

## What verification means

- **CI gate**: `tools/validate_index.py` verifies every publisher
  identity signature and every version signature
  cryptographically. Unsigned, unregistered-publisher or
  badly-signed entries fail; they cannot merge.
- **Website**: cards and package pages show a "Signed" badge with
  the publisher's trust level, and the versions table marks each
  version's Ed25519 signature. The badge is only as strong as the
  gate: it means the signature verified against the registered
  key at index-validation time.
- **Checksum pin**: signing complements, not replaces, the
  SHA-256 artifact pin the Module Hub verifies at install time.

## Key rotation and loss

Generate a new key (`keygen --force` or `--out` a new path),
regenerate your identity record with `publisher`, and open a PR
updating `index/publishers/your_id.toml`; sign new versions with
the new key. Old versions keep verifying against the key that was
registered when they were published only if the old record is
kept in git history — after rotation, re-signing the current
version in the same PR keeps the live index verifiable. If you
lose your private key, nobody can sign as the old key again;
rotation is the recovery path, and the maintainer re-checks your
identity URL before merging it.

## Honest limits

- Identity verification is maintainer review of a public identity
  URL plus key-possession proof — it is not government ID, domain
  control proof, or a transparency log. A compromised maintainer
  account or a merged malicious PR is out of scope.
- There is no revocation list yet; a compromised key is handled by
  a rotation PR and maintainer review.
- The editor Hub dock does not yet verify signatures at install
  time; verification happens at the index gate and the checksum
  pin at install. Install-time signature verification in the
  Module Hub is future work, not claimed.

## Post-quantum hybrid leg (ML-DSA-65)

Additive transition: a publisher may register
`mldsa_public_key` (`mldsa65:` + 3904 hex, FIPS 204 ML-DSA-65)
and a version may carry `mldsa_signature` (`mldsa65:` + 6618 hex)
over the same canonical payload, plus an optional `sha384` pin.
When present, the ML-DSA leg must verify — if no ML-DSA
implementation is available the validator fails loud rather than
accepting it unverified. Classical-only entries remain valid
during the transition; mandatory Ed25519 is unchanged. Entry
size grows by roughly 5 KB when the leg is present.
