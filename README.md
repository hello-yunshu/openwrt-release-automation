# openwrt-release-automation

Shared OpenWrt release-watcher and LuCI UI-gate infrastructure for `hello-yunshu` package repositories.

It provides:

- a composite GitHub Action at `.github/actions/watch-openwrt/action.yml` that checks out the caller repository, detects new `stable_version` / `oldstable_version` point releases, opens/updates a qualification pull request, waits for checks, and merges only when green;
- a reusable workflow at `.github/workflows/reusable-real-luci-ui.yml` that prepares a disposable OpenWrt rootfs container with real LuCI and runs the caller repository's Real LuCI UI gate suites (`cfi`, `nginx`, `upnp`, `pm`);
- shared Python implementation under `src/openwrt_release_automation/` with tests under `tests/`;
- a standardized `templates/openwrt_targets.py` template that is rendered into each repository's local `scripts/openwrt_targets.py` so CI and tests still work offline with a direct import or `python3 scripts/openwrt_targets.py`.

Repository-specific version-file updates live in the caller repository as thin adapters. They are executed by the shared runner through the `detect(root, index)` / `write(root, detection)` protocol; rill's release-note and Makefile bump logic is not hardcoded here.

## Calling the shared action

```yaml
permissions:
  contents: write
  pull-requests: write
  issues: write
  actions: read

jobs:
  watch:
    runs-on: ubuntu-latest
    timeout-minutes: 180
    steps:
      - uses: hello-yunshu/openwrt-release-automation/.github/actions/watch-openwrt@v1.0.1
        with:
          token: ${{ secrets.PIN_PUSH_TOKEN || secrets.FEED_DISPATCH_TOKEN || github.token }}
```

The caller keeps its own `on.schedule` cron and minimal `permissions`. Pin the action to an immutable tag or commit SHA.

Optional repository configuration lives at `.github/openwrt-release-watch.json`; omitted keys use the defaults in `src/openwrt_release_automation/config.py`.

## Calling the shared Real LuCI UI Gate

`.github/workflows/reusable-real-luci-ui.yml` is the shared environment and execution wrapper for the four LuCI plugin repositories. Callers keep their own `.github/workflows/real-luci-ui.yml` (triggers, permissions, concurrency, `real-luci-ui` compatibility job), `tests/real-luci-ui-provision.sh` and `tests/real-luci-ui*.cjs` assertion scripts, and pass a `suite` value (`cfi`, `nginx`, `upnp` or `pm`):

```yaml
jobs:
  ui_gate:
    uses: hello-yunshu/openwrt-release-automation/.github/workflows/reusable-real-luci-ui.yml@real-luci-ui-gate-v1
    with:
      suite: cfi
      mode: smoke
      language: auto
      timeout_minutes: 90
```

The shared workflow resolves the language matrix, boots `openwrt/rootfs:x86_64-24.10.8`, installs packages with bounded retries, compiles the selected LuCI catalog, installs Playwright and the checksum-pinned Aurora theme, provisions the caller working tree, runs the suite scripts, uploads evidence and cleans up the container. Callers reference the single version tag `real-luci-ui-gate-v1`; upgrade by moving that tag to a newer shared commit rather than pinning a commit SHA.

## Built-in adapter

Repositories whose watcher only advances same-series rows in `metadata/openwrt-targets.json` use:

```json
{"adapter": "builtin:targets_registry"}
```

This covers `luci-app-nginx-manager` and `luci-app-upnp-nat-relay`.

## Repository adapters

Repositories with extra release files keep a thin `scripts/watch_openwrt_releases.py` exposing:

```python
def detect(root: Path, index: dict) -> dict:
    # return {"changed": bool, "versions": list[str], "manual": list[str],
    #         "messages": list[str], "state": <opaque plan>}

def write(root: Path, detection: dict) -> list[str]:
    # apply the plan in place and return touched repository-relative paths
```

Set `"adapter": "scripts/watch_openwrt_releases.py"` in the repository configuration.

## Target registry template

```bash
python3 scripts/render_openwrt_targets.py --profile pkgtype-sdk --output path/to/scripts/openwrt_targets.py
python3 scripts/render_openwrt_targets.py --profile native-matrix --check --output path/to/scripts/openwrt_targets.py
python3 scripts/check_template_drift.py --repos-root /path/to/GitHub
python3 scripts/check_template_drift.py --remote
```

Generated files carry `TEMPLATE_VERSION` and `TEMPLATE_PROFILE` constants. The shared repository's `Template drift` workflow checks remote copies against the current template.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```