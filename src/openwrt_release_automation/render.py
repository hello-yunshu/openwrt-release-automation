"""Render configured watcher messages for the composite action shell steps."""
from __future__ import annotations

import argparse
from pathlib import Path

from .config import load_config, render_key


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=".github/openwrt-release-watch.json")
    parser.add_argument("--key")
    parser.add_argument("--get")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--root", default=".")
    args = parser.parse_args()

    config = load_config(Path(args.root), args.config)
    if args.get:
        value = config.get(args.get)
        if value is None:
            raise SystemExit(f"unknown configuration key: {args.get}")
        print(value)
        return 0
    if not args.key:
        parser.error("choose --get or --key")
    values: dict[str, object] = {}
    for item in args.set:
        if "=" not in item:
            parser.error(f"--set must be KEY=VALUE: {item}")
        key, value = item.split("=", 1)
        values[key] = value
    print(render_key(config, args.key, values))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())