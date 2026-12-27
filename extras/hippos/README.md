# Xenia Manager in HippOS's Content Downloader

> **Status: not in the Content Downloader yet.** The entry below has to be
> added to HippOS's catalog: `hippos-linux/hippos-site`,
> `public/store/content-catalog.json` (the `packages` list).

`content-catalog-entry.json` is the entry, written by
`python3 tools/hippos_catalog_entry.py` for the current version. It's a
`script` package, the same kind as the catalog's Xbox Cloud Gaming and Amazon
Luna entries:

* `script.url` / `script.sha256`: `install.sh` at the release tag, and its
  checksum for HippOS to review. With `script.latest` the store installs the
  newest release instead (GitHub's latest release, published by
  `.github/workflows/release.yml` for every version), passing the tag as
  `XM_REF`.
* `script.env.XM_INSTALLED_BY=hippos-store`: Xenia Manager hides its own
  uninstaller, since the Content Downloader uninstalls it.
* `installed_path`: `/userdata/system/xenia-manager/VERSION`, which every
  install writes and the uninstaller removes.
* `arch`: `amd64` (Xenia only runs on x86_64).

Checked against HippOS's own store code (`hippos-store`,
`hippos_store_catalog.py`): the entry resolves to the release's `install.sh`
with `XM_REF` and `XM_INSTALLED_BY`, shows on x86_64 only, and is installed and
removed as the `hippos` user. `tests/test_hippos_store.py` runs the same flow
against a sandbox.

Regenerate the entry after each release (the tag and checksum change); the
`latest` lookup means an older entry still installs the newest release.
