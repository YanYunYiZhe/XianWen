# 地图插件样例（map-example）

最小地图插件：只有 `plugin.toml` 和 `ui.json`，**没有** `content/events.toml`、
**没有** `content/people.json`。它不定义地点，也不写 `GameState`：

- 地点列表、当前位置、不可移动原因全部由宿主从核心状态读取；
- 点“前往”时由宿主调用核心移动入口，核心负责版本、位置和事件簿；
- 插件只声明入口、面板标题、字段名和按钮文案。

## 试用

把本目录复制成 `plugins/map-example`，启动游戏时勾选「山河舆图」即可。
`plugins.toml` 写 `enabled = ["map-example"]` 可设为本局默认启用。

## 声明要点

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| `panel.kind` | `"map_view"` | 地图面板；与人物面板 `"list_detail"` 互斥 |
| `panel.data_source` | `"map"` | 必填，声明面板数据来自地图，而不是插件私有状态 |
| `panel.locations_key` | `"locations"` | 宿主把地点列表放在这个键下 |
| `panel.current_key` | `"current_location_id"` | 宿主把当前位置 ID 放在这个键下 |
| `panel.blocked_key` | `"blocked_reason"` | 整块地图的封锁原因，空字符串表示可移动 |
| `panel.move.id` | `"move"` | 移动请求里的 `action_id` |
| `panel.move.result_text` | 可选 | 只允许 `{from_name}`、`{to_name}` 两个占位符 |

不允许出现 `locations` 表、路线、旅费等字段：多一个字段就会被加载器拒绝，
避免插件自带一套和核心不一致的地点。
