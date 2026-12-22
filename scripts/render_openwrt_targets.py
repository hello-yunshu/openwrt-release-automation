#!/usr/bin/env python3
"""Render a standardized local scripts/openwrt_targets.py from the shared template."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "openwrt_targets.py"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
PROFILES = ("pkgtype-sdk", "native-matrix", "runtime-registry")


def render(profile: str) -> str:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile: {profile!r}")
    text = TEMPLATE.read_text(encoding="utf-8")
    text = text.replace("__TEMPLATE_VERSION__", VERSION)
    text = text.replace("__TEMPLATE_PROFILE__", profile)
    if "__TEMPLATE_" in text:
        raise RuntimeError("unresolved template token")
    return text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = render(args.profile)
    if args.check:
        if not args.output:
            parser.error("--check requires --output")
        current = args.output.read_text(encoding="utf-8")
        if current != rendered:
            print(f"{args.output}: differs from shared template v{VERSION} ({args.profile})",
                  file=sys.stderr)
            return 1
        print(f"{args.output}: template v{VERSION} ({args.profile}) in sync")
        return 0
    if not args.output:
        print(rendered, end="")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"wrote {args.output} (template v{VERSION}, profile {args.profile})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())