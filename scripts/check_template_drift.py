#!/usr/bin/env python3
"""Check repository copies of scripts/openwrt_targets.py against the shared template."""
from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

from render_openwrt_targets import VERSION, render

REPOSITORIES = {
    "luci-app-nginx-manager": "pkgtype-sdk",
    "luci-app-upnp-nat-relay": "pkgtype-sdk",
    "luci-app-performance-manager": "native-matrix",
    "rill-openwrt-packages": "runtime-registry",
}


def check_local(root: Path) -> int:
    failures = 0
    for repo, profile in REPOSITORIES.items():
        path = root / repo / "scripts" / "openwrt_targets.py"
        if not path.exists():
            print(f"MISSING {path}")
            failures += 1
            continue
        if path.read_text(encoding="utf-8") != render(profile):
            print(f"DRIFT {path} (expected template v{VERSION}, {profile})")
            failures += 1
        else:
            print(f"OK {repo} ({profile}, template v{VERSION})")
    return 1 if failures else 0


def check_remote(owner: str, ref: str = "main") -> int:
    failures = 0
    for repo, profile in REPOSITORIES.items():
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/scripts/openwrt_targets.py"
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                text = response.read().decode("utf-8")
        except Exception as error:  # noqa: BLE001
            print(f"ERROR {repo}: {error}")
            failures += 1
            continue
        if text != render(profile):
            print(f"DRIFT {repo} (expected template v{VERSION}, {profile})")
            failures += 1
        else:
            print(f"OK {repo} ({profile}, template v{VERSION})")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repos-root", type=Path)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--owner", default="hello-yunshu")
    parser.add_argument("--ref", default="main")
    args = parser.parse_args()
    if args.remote:
        return check_remote(args.owner, args.ref)
    if not args.repos_root:
        parser.error("choose --repos-root or --remote")
    return check_local(args.repos_root)


if __name__ == "__main__":
    raise SystemExit(main())