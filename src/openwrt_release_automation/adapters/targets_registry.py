"""Built-in adapter for simple pkgtype/sdkSwap OpenWrt target registries."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ADAPTER_NAME = "targets_registry"


@dataclass
class Plan:
    versions: list[str]
    rows: list[dict]
    manual: list[str]


def version_key(value: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+(?:\.\d+)+", value):
        raise ValueError(f"invalid OpenWrt version: {value!r}")
    return tuple(int(part) for part in value.split("."))


def series(version: str) -> str:
    return ".".join(version.split(".")[:2])


def stable_versions(index: dict) -> list[str]:
    versions = []
    for key in ("stable_version", "oldstable_version"):
        value = index.get(key)
        if isinstance(value, str) and re.fullmatch(r"\d+\.\d+\.\d+", value) and value not in versions:
            versions.append(value)
    if not versions:
        raise ValueError("versions index contains no stable_version/oldstable_version")
    return versions


def plan(index: dict, current: list[dict]) -> Plan:
    rows = [dict(row) for row in current]
    manual: list[str] = []
    for version in stable_versions(index):
        existing_series = [row for row in rows if series(row["openwrtVersion"]) == series(version)]
        if not existing_series:
            manual.append(version)
            continue
        template = dict(max(existing_series, key=lambda row: version_key(row["openwrtVersion"])))
        if template["openwrtVersion"] == version:
            continue
        updated = dict(template)
        updated["openwrtVersion"] = version
        updated["sdkSwap"] = True
        rows = [row for row in rows if row["pkgtype"] != template["pkgtype"]] + [updated]
    rows.sort(key=lambda row: row["pkgtype"])
    changed = any(
        (row["openwrtVersion"], row["pkgtype"], row["arch"], row["sdkImageBranch"], row["sdkSwap"])
        not in {(old["openwrtVersion"], old["pkgtype"], old["arch"], old["sdkImageBranch"], old["sdkSwap"])
                for old in current}
        for row in rows
    )
    versions = sorted(
        {row["openwrtVersion"] for row in rows} - {row["openwrtVersion"] for row in current},
        key=version_key,
    )
    return Plan(versions=versions if changed else [], rows=rows if changed else current, manual=manual)


def apply(root: Path, change: Plan) -> None:
    if not change.versions:
        return
    path = Path(root) / "metadata/openwrt-targets.json"
    path.write_text(json.dumps({"schemaVersion": 1, "targets": change.rows}, indent=2) + "\n",
                    encoding="utf-8")


def _load_repo_targets(root: Path):
    path = Path(root) / "scripts" / "openwrt_targets.py"
    spec = importlib.util.spec_from_file_location("_openwrt_targets_in_repo", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def detect(root: Path, index: dict) -> dict:
    rows = _load_repo_targets(root).load(Path(root))
    change = plan(index, rows)
    messages = [f"  {version}: package target advanced" for version in change.versions]
    messages.extend(f"  {version}: new release series needs manual target review"
                    for version in change.manual)
    return {
        "changed": bool(change.versions),
        "versions": list(change.versions),
        "manual": list(change.manual),
        "messages": messages,
        "state": change,
    }


def write(root: Path, detection: dict) -> list[str]:
    change = detection["state"]
    if not change.versions:
        return []
    apply(Path(root), change)
    return ["metadata/openwrt-targets.json"]