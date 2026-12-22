"""Shared OpenWrt release watcher command-line runner."""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

from .config import load_config
from .versions import DEFAULT_VERSIONS_URL, fetch_versions


def load_adapter(spec: str, root: Path) -> ModuleType:
    if spec.startswith("builtin:"):
        name = spec.split(":", 1)[1]
        if name == "targets_registry":
            return importlib.import_module("openwrt_release_automation.adapters.targets_registry")
        raise ValueError(f"unknown built-in adapter: {name!r}")
    path = Path(spec)
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        raise FileNotFoundError(f"watcher adapter not found: {path}")
    if str(path.parent) not in sys.path:
        sys.path.insert(0, str(path.parent))
    module_name = f"_openwrt_release_watch_adapter_{abs(hash(str(path)))}"
    module_spec = importlib.util.spec_from_file_location(module_name, path)
    if module_spec is None or module_spec.loader is None:
        raise RuntimeError(f"cannot load watcher adapter: {path}")
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_name] = module
    module_spec.loader.exec_module(module)
    if not callable(getattr(module, "detect", None)) or not callable(getattr(module, "write", None)):
        raise RuntimeError(f"{path}: adapter must define detect(root, index) and write(root, detection)")
    return module


def _normalize_versions(values) -> list[str]:
    result = []
    for item in values or []:
        if isinstance(item, dict):
            item = item.get("version")
        if item is not None:
            result.append(str(item))
    return result


def run(root: Path, index: dict, config: dict, *, write: bool = False) -> tuple[dict, list[str]]:
    adapter = load_adapter(str(config["adapter"]), root)
    detection = adapter.detect(root, index)
    if not isinstance(detection, dict):
        raise ValueError("adapter detect() must return a dict")
    versions = _normalize_versions(detection.get("versions"))
    manual = _normalize_versions(detection.get("manual"))
    changed = bool(detection.get("changed")) and bool(versions)
    detection["changed"] = changed
    detection["versions"] = versions
    detection["manual"] = manual

    print(f"OpenWrt series candidates: {', '.join(versions) or 'none'}")
    for message in detection.get("messages", []) or []:
        print(message)

    touched: list[str] = []
    if write and changed:
        result = adapter.write(root, detection)
        if result is None:
            result = []
        touched = [str(item).replace("\\", "/") for item in result]
        if touched:
            print("updated: " + ", ".join(touched))
    return detection, touched


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", default=".github/openwrt-release-watch.json")
    parser.add_argument("--adapter")
    parser.add_argument("--versions-file", type=Path)
    parser.add_argument("--versions-url")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--github-output")
    parser.add_argument("--files-output", type=Path)
    args = parser.parse_args(argv)

    root = args.root.resolve()
    config = load_config(root, args.config)
    if args.adapter:
        config["adapter"] = args.adapter

    if args.versions_file:
        index = json.loads(args.versions_file.read_text(encoding="utf-8"))
        if not isinstance(index, dict):
            raise ValueError("versions file must contain a JSON object")
    else:
        url = args.versions_url or str(config.get("versionsUrl") or DEFAULT_VERSIONS_URL)
        index = fetch_versions(url)

    detection, touched = run(root, index, config, write=args.write)

    if args.files_output:
        args.files_output.parent.mkdir(parents=True, exist_ok=True)
        args.files_output.write_text(
            "".join(f"{path}\n" for path in touched), encoding="utf-8"
        )
    if args.github_output:
        lines = {
            "changed": "true" if detection["changed"] else "false",
            "versions": ",".join(detection["versions"]),
            "manual": ",".join(detection["manual"]),
            "files": " ".join(touched),
        }
        with open(args.github_output, "a", encoding="utf-8") as handle:
            for key, value in lines.items():
                handle.write(f"{key}={value}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())