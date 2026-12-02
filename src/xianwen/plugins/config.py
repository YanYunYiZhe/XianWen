"""插件启停配置。

M4 的最小版本：宿主在插件根目录放一个 ``plugins.toml``：

```toml
enabled = ["official-example"]
```

文件不存在或没有 ``enabled`` 键时全部启用；``enabled = []`` 表示一个都不启用。
显式传给加载器的 ``enabled`` 参数优先于文件。
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from xianwen.plugins._toml import is_plugin_id
from xianwen.plugins.errors import PluginConfigError

CONFIG_FILENAME = "plugins.toml"
_CONFIG_FIELDS = frozenset({"enabled"})


@dataclass(frozen=True, slots=True)
class PluginConfig:
    """一次插件启停配置。``enabled`` 为 None 表示全部启用。"""

    enabled: frozenset[str] | None = None


def load_plugin_config(path: Path) -> PluginConfig:
    """读取启停配置；文件不存在时视为全部启用。"""
    if not path.exists():
        return PluginConfig()
    if not path.is_file():
        raise PluginConfigError(f"{path.name} is not a file")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise PluginConfigError(f"cannot read {path.name}") from exc
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise PluginConfigError(f"invalid TOML in {path.name}") from exc
    if not isinstance(data, dict):
        raise PluginConfigError(f"{path.name} must contain a TOML table")

    unknown = set(data) - _CONFIG_FIELDS
    if unknown:
        names = ", ".join(sorted(unknown))
        raise PluginConfigError(f"unknown plugins.toml field: {names}")

    enabled = data.get("enabled")
    if enabled is None:
        return PluginConfig()
    return PluginConfig(enabled=_enabled_ids(enabled))


def resolve_enabled_plugin_ids(
    root: Path,
    enabled: frozenset[str] | None,
) -> frozenset[str] | None:
    """显式参数优先；否则读取 root 下的配置文件。"""
    if enabled is not None:
        return enabled
    return load_plugin_config(root / CONFIG_FILENAME).enabled


def _enabled_ids(value: object) -> frozenset[str]:
    if not isinstance(value, list):
        raise PluginConfigError("plugins.toml enabled must be a list")
    ids: list[str] = []
    for item in value:
        if not is_plugin_id(item):
            raise PluginConfigError(
                f"invalid plugins.toml enabled plugin id: {item!r}"
                " (expected ^[a-z][a-z0-9-]*$, excluding base)"
            )
        ids.append(item)
    return frozenset(ids)
