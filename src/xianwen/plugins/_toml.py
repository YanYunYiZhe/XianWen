"""插件 TOML 读取与通用校验。

v1（旧回合）和 v2（新种子回合）加载器共用，避免两套错误格式。
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any, TypeGuard

from xianwen.plugins.errors import PluginLoadError

_PLUGIN_ID = re.compile(r"^[a-z][a-z0-9-]*$")


def is_plugin_id(value: object) -> TypeGuard[str]:
    """校验插件 ID，并保留基础内容命名空间。"""
    return (
        isinstance(value, str)
        and value != "base"
        and _PLUGIN_ID.fullmatch(value) is not None
    )


def read_toml(path: Path, plugin_id: str) -> dict[str, Any]:
    """读取 UTF-8 TOML；缺失、不可读或语法错误都转成 PluginLoadError。"""
    try:
        if not path.is_file():
            raise PluginLoadError(plugin_id, f"missing {path.name}")
        text = path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise PluginLoadError(plugin_id, f"{path.name} must be UTF-8") from exc
    except OSError as exc:
        raise PluginLoadError(plugin_id, f"cannot read {path.name}") from exc
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise PluginLoadError(plugin_id, f"invalid TOML in {path.name}") from exc


def exact_identifier(value: object, field_name: str, plugin_id: str) -> str:
    """字符串必须非空且首尾无空白。"""
    if not isinstance(value, str) or not value or value != value.strip():
        raise PluginLoadError(plugin_id, f"{field_name} must be a non-empty string")
    return value


def required_text(value: object, field_name: str, plugin_id: str) -> str:
    """去掉首尾空白后必须非空的字符串。"""
    if not isinstance(value, str):
        raise PluginLoadError(plugin_id, f"{field_name} must be a string")
    text = value.strip()
    if not text:
        raise PluginLoadError(plugin_id, f"{field_name} must not be empty")
    return text


def reject_unknown(
    actual: set[str],
    allowed: set[str] | frozenset[str],
    location: str,
    plugin_id: str,
) -> None:
    """拒绝未在契约里声明的表或字段。"""
    unknown = actual - set(allowed)
    if unknown:
        names = ", ".join(sorted(unknown))
        raise PluginLoadError(plugin_id, f"unknown {location} field: {names}")
