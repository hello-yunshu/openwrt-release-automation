"""Repository watcher configuration with shared defaults."""
from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(".github/openwrt-release-watch.json")

DEFAULTS: dict[str, object] = {
    "schemaVersion": 1,
    "adapter": "builtin:targets_registry",
    "versionsUrl": "https://downloads.openwrt.org/.versions.json",
    "waitAttempts": 330,
    "branchPrefix": "chore/openwrt-release",
    "commitSubject": "chore(openwrt): qualify OpenWrt {versions}",
    "prTitle": "chore(openwrt): qualify OpenWrt {versions}",
    "prBody": "自动监听发现 OpenWrt {versions} 新稳定版；已沿用同系列配置推进构建目标。必须等待本 PR 的完整 CI 检查通过后才会自动合并；未通过则保持未合并并记录 issue，不会进入支持矩阵。",
    "manualIssueTitle": "OpenWrt {version} 需要人工确认 target 矩阵",
    "manualIssueBody": "OpenWrt {version} 属于尚未登记的 release series，自动监听不会猜测包管理器或架构映射；请人工确认后追加对应目标配置。",
    "failurePrComment": "OpenWrt {versions} 自动验证未通过（{outcome}），该 PR 保持未合并，候选版本不会进入支持矩阵。失败项：\n{checks}",
    "failureIssueTitle": "OpenWrt {versions} 自动验证未通过，已阻止进入支持矩阵",
    "failureIssueBody": "OpenWrt {versions} 的 qualification 未通过（{outcome}），已阻止合并与发布。\n- PR: {pr_url}\n- 失败/未通过检查:\n{checks}\n\n修复或上游 SDK 就绪后，下一次定时运行会自动更新同一 PR 并重新验证；通过后才会合并。",
    "successIssueComment": "OpenWrt {versions} 重新验证通过并已自动合并 PR #{pr}，自动关闭该阻止记录。",
}


def load_config(root: Path, config_path: str | Path | None = None) -> dict:
    root = Path(root)
    rel = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    path = rel if rel.is_absolute() else root / rel
    config = dict(DEFAULTS)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{path}: configuration must be a JSON object")
        if data.get("schemaVersion", 1) != 1:
            raise ValueError(f"{path}: unsupported schemaVersion")
        config.update(data)
    config["_path"] = str(path)
    return config


def render_text(text: str, values: dict[str, object]) -> str:
    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in values:
            return str(values[key])
        return match.group(0)

    return re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", replace, str(text))


def render_key(config: dict, key: str, values: dict[str, object]) -> str:
    if key not in config:
        raise KeyError(f"unknown configuration key: {key}")
    return render_text(str(config[key]), values)