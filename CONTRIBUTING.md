# Publishing to the Tork Store

The store is an index, not a host. Your package stays in your own
repository, on any git host; the index entry points at it.

## Steps

The dedicated developer tool does the mechanical parts —
manifest creation, checksum pin, validation, PR preparation:

```bash
python3 tools/tork_publish.py init --name my_plugin ...   # entry
python3 tools/tork_publish.py validate my_plugin.toml --index index/packages
python3 tools/tork_publish.py pr my_plugin.toml --index-checkout ../tork-store
```

See [`docs/publish-tool.md`](docs/publish-tool.md). Manually:

1. Host the package in a public git repository. Tag releases;
   prebuilt artifacts go on your own release hosting.
2. Fork this repository and add one file:
   `index/packages/<name>.toml` (copy
   [`docs/entry-template.toml`](docs/entry-template.toml)).
   The file name must match `package.name`.
3. Validate locally:
   `python3 tools/validate_index.py`
4. Open a pull request. CI runs the same validator plus the test
   suite automatically.
5. A maintainer reviews the entry — licence, source repository,
   checksum pins, name conflicts — and merges manually.
   There is no auto-merge, and a green check alone does not
   publish anything.

## Rules enforced by the validator

- `licence` is mandatory; state the package's real licence.
- `prebuilt` versions must carry an https `artifact_url` and a
  64-hex `sha256` pin of the exact artifact.
- Names are lowercase slugs; names confusable with an existing
  package (differing only by `-`/`_`) are rejected.
- Unknown keys are an error, so typos cannot slip through.
- Restricted components must set `never_default = true` under
  `[policy]`; they are never enabled implicitly.

## Updates

A new version is a PR editing your entry's `[[versions]]` list.
Never change a published version's checksum: publish a new
version instead. Yanked versions are removed by PR with the
reason stated; projects already pinning them in `tork.lock`
keep working from their offline cache.
