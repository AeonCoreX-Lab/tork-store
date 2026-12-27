# Publishing to the Tork Store

The store is an index, not a host. Your package stays in your own
repository, on any git host; the index entry points at it.

## Steps

The dedicated developer tool does the mechanical parts —
manifest creation, checksum pin, validation, PR preparation:

```bash
python3 tools/tork_publish.py keygen                       # one-time
python3 tools/tork_publish.py publisher --id my_id ...    # identity record
python3 tools/tork_publish.py init --name my_plugin --publisher my_id ...
python3 tools/tork_publish.py validate my_plugin.toml --index index/packages
python3 tools/tork_publish.py pr my_plugin.toml --index-checkout ../tork-store \
    --publisher-file my_id.toml
```

See [`docs/publish-tool.md`](docs/publish-tool.md). Manually:

1. Register your publisher identity (mandatory, one-time):
   `keygen`, then `publisher` — see
   [`docs/signing.md`](docs/signing.md). Your first PR adds
   `index/publishers/<your-id>.toml`; a maintainer verifies your
   identity URL.
2. Host the package in a public git repository. Tag releases;
   prebuilt artifacts go on your own release hosting.
3. Fork this repository and add one file:
   `index/packages/<name>.toml` (copy
   [`docs/entry-template.toml`](docs/entry-template.toml)).
   The file name must match `package.name`.
4. Validate locally and regenerate the checked-in index files
   (`index.json` + the crates.io-style `sparse/` tree; CI checks
   both are fresh). The `pr` command above does this for you:
   `python3 tools/validate_index.py --emit-json index.json
   --emit-sparse sparse`
5. Open a pull request. CI runs the same validator plus the test
   suite automatically, including cryptographic signature
   verification.
6. A maintainer reviews the entry — publisher identity, licence,
   source repository, checksum pins, name conflicts — and merges
   manually.
   There is no auto-merge, and a green check alone does not
   publish anything.

## Rules enforced by the validator

- Publisher identity registration and Ed25519 signing are
  mandatory: `package.publisher` must be a registered publisher
  and every version's `signature` must verify against their key.
  Unsigned versions cannot merge.
- `licence` is mandatory; state the package's real licence.
- `prebuilt` versions must carry an https `artifact_url` and a
  64-hex `sha256` pin of the exact artifact.
- Names are lowercase slugs; names confusable with an existing
  package (differing only by `-`/`_`) are rejected.
- Unknown keys are an error, so typos cannot slip through.
- Restricted components must set `never_default = true` under
  `[policy]`; they are never enabled implicitly.

## Updates

A new version is a PR editing your entry's `[[versions]]` list,
signed with your registered key. Never change a published
version's checksum: publish a new version instead. Yanked versions are removed by PR with the
reason stated; projects already pinning them in `tork.lock`
keep working from their offline cache.
