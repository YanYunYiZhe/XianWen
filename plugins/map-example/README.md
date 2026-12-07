# map-example · 云州舆图

地图示例插件。**只做四件事**：显示已登记地点 → 点击前往 → 更新位置 → 随存档恢复。

目录里只有 `plugin.toml` 和 `ui.json`：没有 `people.json`，没有 `events.toml`，也不声明任何地点——地点是核心的状态，不是插件的内容。

## 声明了什么

`ui.json` 用 `kind = "map_view"` + `data_source = "map"` 表达「这块面板的数据来自核心地图」，宿主据此分派到地图面板投影与移动入口，不会走人物面板那条路。

| 字段 | 值 | 说明 |
| --- | --- | --- |
| `entry.id` / `panel.id` | `places` | 必须一致，顶栏入口与面板同 ID |
| `entry.slot` | `game.navigation` | 顶栏导航 |
| `entry.order` | `200` | 人物志默认 100，地图排在它后面 |
| `panel.title` | 云州舆图 | 面板标题 |
| `panel.locations_key` | `locations` | 宿主投影的地点数组键名 |
| `panel.current_key` | `current_location_id` | 当前所在地 |
| `panel.blocked_key` | `blocked_reason` | 整块面板不可移动时的原因，空串表示可移动 |
| `panel.move.id` | `travel` | 提交时的 `action_id` |
| `panel.move.result_text` | 你从{from_name}动身，前往{to_name}。 | 只允许 `{from_name}` / `{to_name}` 两个占位符 |

## 数据从哪来（不由插件提供）

`read_map_panel` 从 `state.world.dynamic.locations` 与玩家位置投影，每个地点带 `id`、`name`、`description`、`is_current`、`can_move_to`、`reason`。插件不维护地点表，也不重写原因文案：核心改了措辞，面板跟着变。

- `is_current = true`：`reason` 是「你已经在此地。」，前往不可用；
- 有待选事件：整块面板 `blocked_reason` 是「请先完成当前事件，再前往其他地点。」，所有地点不可移动；
- 本局结束：`blocked_reason` 是「本局已结束，不能移动。」

## 行动

`travel` 复用 `POST /game/plugins/actions`，不新增 HTTP 接口：

```
plugin_id=map-example & panel_id=places & action_id=travel
target_location_id=<地点 id> & expected_version=<存档 world.core.state_version>
```

宿主把它映射成 `MapMoveRequest` 并调用 `execute_map_move`，核心成功前不产生任何状态变化。失败码：`stale_version`（贴新了，提示重开面板）、`already_there`、`turn_pending`、`game_ended`、`invalid_target`、`invalid_action`、`map_unavailable`、`move_failed`。

## 存档

不新增字段。地图视图不落盘，每次由恢复后的 `state` 重建；移动结果就是一份新的 `GameState`，位置与事件簿一起原子提交。

## 与人物插件的分工

| | 看什么 | 数据来源 |
| --- | --- | --- |
| 舆图（本插件） | 能去哪、当前在哪 | 核心地图视图 |
| 人物志 | 遇见过谁、好感与委托 | 插件私有进度 |

两边都不做二次存储。移动会追加一条事件簿记录，「足迹」自动跟着变；移动到落霞古涧后阿岚的交谈按钮禁用，原因是「到青石村口才能与阿岚交谈。」，回村口恢复。

## 验证清单

1. 开局：列表只有青石村口，标「当前所在」，前往不可用；
2. 前往落霞古涧：位置更新、版本 +1、年份与回合不变，`result_text` 用本插件声明的模板；
3. 读档：`location_id` 是落霞古涧，刷新后地图仍停在落霞古涧；
4. 移动到别处后打开人物志：阿岚交谈禁用并给出地点原因；
5. 有待选事件时打开地图：所有地点不可前往，原因统一是「请先完成当前事件，再前往其他地点。」；
6. 用旧版本重复提交：拿到 `stale_version`，位置不变。

前 6 条在 `tests/integration/test_map_example_plugin.py` 里有对应用例，第 2 条同时覆盖真实核心入口（等 #46 合入 develop 后不再跳过）。
