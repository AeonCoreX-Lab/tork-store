## Package

- Name:
- Kind: plugin / asset / module / template
- Source repository:
- Licence:

## Checklist

- [ ] Entry file is `index/packages/<name>.toml` and the name matches
- [ ] `python3 tools/validate_index.py` passes locally
- [ ] Prebuilt versions carry https artifact URLs and SHA-256 pins
- [ ] The licence stated is the package's real licence
- [ ] Restricted components set `never_default = true`
- [ ] I understand merging is a maintainer decision; green CI alone
      does not publish the package
