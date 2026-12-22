"""Shared OpenWrt versions index helpers."""
from __future__ import annotations

import json
import re
import urllib.request

DEFAULT_VERSIONS_URL = "https://downloads.openwrt.org/.versions.json"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_INVALID_STABLE_VERSIONS = {}


def fetch_versions(url: str = DEFAULT_VERSIONS_URL) -> dict:
    with urllib.request.urlopen(url, timeout=30) as response:
        data = json.load(response)
    if not isinstance(data, dict):
        raise ValueError("versions index is not a JSON object")
    return data


def stable_versions(index: dict, require: bool = True) -> list[str]:
    versions: list[str] = []
    for key in ("stable_version", "oldstable_version"):
        value = index.get(key)
        if not isinstance(value, str) or not SEMVER.fullmatch(value):
            continue
        if value not in versions:
            versions.append(value)
    if require and not versions:
        raise ValueError("versions index contains no stable_version/oldstable_version")
    return versions


def series(version: str) -> str:
    return ".".join(version.split(".")[:2])


def version_key(value: str) -> tuple[int, ...]:
    if not SEMVER.fullmatch(value):
        raise ValueError(f"invalid OpenWrt version: {value!r}")
    return tuple(int(part) for part in value.split("."))