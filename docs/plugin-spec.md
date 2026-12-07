# XianWen 插件契约 v1

- 状态：v1 已合并；v2 草案
- 更新时间：2026-11-30
- 适用代码：`api_version = "1"` 服务 `LegacyGameState` 兼容回合；`"2"` 服务新种子回合，见第 10 节
- 读者：插件作者和加载器实现
- 平台设计、调用时序与验收：`docs/plugin-prd-v1.md`

本文是第一周纯数据插件的文件格式。v1 只服务 `LegacyGameState` 兼容回合，效果只使用 `ChoiceEffect.cultivation_delta`。接入 `StandardEffect` 留到 `api_version = "2"`。

加载器按本文把插件事件转换成核心公开类型。插件不读取、不修改 `GameState`。

`docs/契约文档.md` 里的 `SeedEvent`、`SeedChoice` 和 `StandardEffect` 是后续契约。第一周加载器不读取那些字段。地点、声望、好感、物品和 `PlayerState.location_id` 不属于 `api_version = "1"`。

## 1. 插件目录

```text
plugins/<plugin-id>/
├── plugin.toml
└── content/
    └── events.toml
```

目录名必须等于 `plugin.toml` 里的 `id`。第一周不读取 `rules.py`、`locations.toml`、`characters.toml` 或 `endings.toml`。这些文件即使存在也不执行、不注册。

## 2. plugin.toml

必须是一个 `[plugin]` 表，且只包含下面四个字段。注释和空行允许出现，加载器忽略它们。

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `id` | 字符串 | 插件命名空间。匹配 `^[a-z][a-z0-9-]*$`。不能是 `base`。全库唯一。 |
| `name` | 字符串 | 显示名称。去掉首尾空白后不能为空。 |
| `version` | 字符串 | 插件自身版本。去掉首尾空白后不能为空。第一周不解析语义化版本，也不读取兼容范围。推荐写成 `0.1.0`。 |
| `api_version` | 字符串 | 必须正好是 `"1"`。整数 `1` 不合法。 |

```toml
[plugin]
id = "official-example"
name = "官方示例插件"
version = "0.1.0"
api_version = "1"
```

## 3. events.toml

文件的数据只包含 `[[events]]` 数组。每个插件至少有一个事件，同一个文件里可以连续写多个事件。注释和空行允许出现。不认识的表或字段一律拒绝。

每个事件的字段：

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `id` | 字符串 | 见第 4 节。 |
| `fallback_scene_text` | 字符串 | 固定场景文本。去掉首尾空白后不能为空。无 AI 时原样展示。 |
| `choices` | 数组 | 2 到 4 个选项，不能多也不能少。 |

任务书中的 `fallback_text` 就是本文件的 `fallback_scene_text`。

每个选项的字段：

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `id` | 字符串 | 见第 4 节。同一事件内唯一。 |
| `fallback_label` | 字符串 | 选项上显示的固定文字。去掉首尾空白后不能为空。 |
| `fallback_result_text` | 字符串 | 选择后展示的固定结果文本。去掉首尾空白后不能为空。 |
| `effect` | 表 | 见第 5 节。必须存在。 |

## 4. ID

事件 ID 必须正好是 `<plugin-id>.<事件名>`。

- `<plugin-id>` 与清单里的 `id` 完全相同。
- `<事件名>` 匹配 `^[a-z][a-z0-9_]*$`。
- 整个 ID 里只能有一个点。
- 作者自己写完整 ID。加载器只校验，不自动补前缀。
- 事件 ID 在全库唯一，不能占用 `base.morning_training`。

选项 ID 匹配 `^[a-z][a-z0-9_]*$`。它只需要在所属事件内唯一，不需要全局唯一，也不加插件前缀。

## 5. 效果

第一周只允许一种效果，对应现在核心里的 `ChoiceEffect`：

```toml
effect = { cultivation_delta = 1 }
```

- `effect` 里只能有 `cultivation_delta` 这一个键。
- 值必须是整数，可以为负。加载器不因为负数拒绝插件。
- 核心 `apply_choice()` 把这个整数直接加到修为上，不把结果夹到 0。
- 当前存档要求结算后的修为大于等于 0。结果小于 0 时，存档拒绝保存。这是存档失败，不是插件加载失败。
- 作者自测请使用不会使修为低于 0 的值。
- 声望、好感、物品、标记、地点切换都不是 `api_version = "1"` 的效果。
- 新效果以后用新的 `api_version` 增加，不在 `"1"` 里追加字段。

## 6. 转换成核心类型

加载器成功后，每个事件变成一个核心 `Event`：

| 插件字段 | 核心字段 |
| --- | --- |
| `id` | `Event.id` |
| `fallback_scene_text` | `Event.scene_text` |
| `choices[].id` | `Choice.id` |
| `choices[].fallback_label` | `Choice.label` |
| `choices[].fallback_result_text` | `Choice.result_text` |
| `choices[].effect.cultivation_delta` | `ChoiceEffect.cultivation_delta` |

状态变化仍只由 `apply_choice()` 应用。插件文件里不能出现 `GameState`，也不能提交新的状态快照。

## 7. 拒绝插件

出现下列任一情况时，拒绝整个插件，不注册它的任何事件：

- 缺少必填字段，或文本去掉空白后为空。
- `api_version` 不是 `"1"`。
- 插件 ID、事件 ID 或选项 ID 不符合第 4 节。
- 事件 ID 的命名空间不属于该插件。
- 选项数量不是 2 到 4 个。
- `effect` 缺少 `cultivation_delta`，或出现其他效果字段。
- 出现本文没有列出的字段或表。注释和空行不算字段。
- 插件 ID 与已经成功加载的插件重复。后加载的那一个被拒绝，先加载的保留。

加载失败时抛出 `PluginLoadError`，不静默跳过：

```python
class PluginLoadError(Exception):
    plugin_id: str  # 失败插件的 ID
    reason: str  # 可读的失败原因
```

异常文本里必须同时能看到 `plugin_id` 和 `reason`。加载器把该插件的校验失败转成这一个异常。宿主捕获它后继续运行，不让这个插件中断进程。

一个插件被拒绝后，基础事件 `base.morning_training` 仍然可用。其他已经成功加载的插件也保留。

## 8. 完整示例

```toml
# plugins/official-example/plugin.toml
[plugin]
id = "official-example"
name = "官方示例插件"
version = "0.1.0"
api_version = "1"
```

```toml
# plugins/official-example/content/events.toml
[[events]]
id = "official-example.meet_traveler"
fallback_scene_text = "青石镇外，老槐树下有一位披蓑衣的旅人正在歇脚。镇外山道通往后山，竹篮里飘出淡淡的草药香。"

[[events.choices]]
id = "talk"
fallback_label = "上前与旅人攀谈几句"
fallback_result_text = "旅人笑了笑，与你论了几句吐纳之道，你只觉灵台清朗，修为隐隐有所增长。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "leave"
fallback_label = "默默绕开，继续赶路"
fallback_result_text = "你没有打扰旅人，沿着石板路继续往前走，今日修为一无所增。"
effect = { cultivation_delta = 0 }

[[events]]
id = "official-example.night_meditation"
fallback_scene_text = "入夜后灵气转浓，你在院中盘坐。"

[[events.choices]]
id = "meditate"
fallback_label = "继续打坐"
fallback_result_text = "你多守了一炷香，修为又进了一分。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "sleep"
fallback_label = "收功就寝"
fallback_result_text = "你按时歇下，今夜修为没有增加。"
effect = { cultivation_delta = 0 }
```

同一个 `events.toml` 里用下一个 `[[events]]` 开始另一个事件。后一个事件的选项只属于它自己。地点背景写在 `fallback_scene_text` 里。不要写 `location_id`、`location_name` 或 `locations.toml`。

## 9. 加载器（v1，已实现）

`src/xianwen/plugins/loader.py` 已按本文把插件事件编译成 legacy `Event`，由 `load_plugins(root)` 扫描并注册；失败插件被隔离，基础事件仍可用。对应测试见 `tests/unit/test_plugin_loader.py`。

## 10. api_version = "2"（草案）

v2 把同一套目录编译成新种子回合的 `SeedEvent`，供 `prepare_turn(state, rng, seeds=(*BASE_SEEDS, *registry.events))` 使用。平台设计与验收见 `docs/plugin-prd-v1.md`；本节的格式在评审通过前视为草案。

与 v1 的差异：

- `plugin.toml` 的 `api_version` 必须是 `"2"`；其余字段与 v1 相同。
- 事件新增可选字段：`category`、`weight`、`tags`、`location_ids`、`time_slots`、`character_ids`、`required_state`。
- 选项新增可选字段 `result_hint`；`effect` 的格式不变，仍只有 `cultivation_delta`。
- 默认值：`category = "plugin"`；`weight = 1`；`ai_prompt` 取 `fallback_scene_text`；`result_hint` 取 `fallback_result_text`。

`character_ids` 不只是备注：它是**人物进入 AI 世界摘要的唯一入口**。`build_world_context` 只从
「候选事件的 `character_ids`」和「本局事件簿里记过的互动」收集人物，`register_plugin_characters`
登记的人物本身不会自动出现在摘要里。写了人物插件却没在事件里声明 `character_ids`，
模型写出来的场景里就不会有这个人，而插件面板照常显示——这个不一致不会报错，只会静默发生。

另外：`required_state` 只认 `min_year / max_year / min_cultivation / max_cultivation /
required_flags / forbidden_flags`，**读不到插件自己的状态字段**（好感、任务进度等）。
要用好感或任务进度做门控，目前只能走人物行动的前置条件，事件侧没有这个能力。
`location_ids` 只能写**静态地点 ID**（基础地点，或开局前登记的插件地点）。核心会在本局运行时
生成地点（形如 `gen.location.1.1`），这些 ID 生成前不存在，插件声明里写不出来，也不会匹配——
想让事件只在自己设计的地点出现，就把 `location_ids` 写全。反过来，`location_ids` **留空等于
不限地点**：空 `location_ids` 的事件在生成地点同样进候选，并且一旦它合格，核心那条
「该地没有合格候选就原地歇息 / 返村」的退路（`base.travel_rest`）就不会补位。
边界用例见 `tests/integration/test_plugin_generated_location_boundary.py`。

```toml
[plugin]
id = "official-example"
name = "官方示例插件"
version = "0.1.0"
api_version = "2"
```

```toml
[[events]]
id = "official-example.meet_traveler"
fallback_scene_text = "青石镇外，一位旅人正在歇脚。"
category = "social"
weight = 2
tags = ["traveler"]
required_state = { min_year = 2 }

[[events.choices]]
id = "talk"
fallback_label = "上前攀谈"
fallback_result_text = "你与旅人论道，修为有所增长。"
result_hint = "旅人愿意多聊几句，你从吐纳法中有所得。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "leave"
fallback_label = "绕开离开"
fallback_result_text = "你继续赶路，修为没有变化。"
effect = { cultivation_delta = 0 }
```

v2 目前的边界：

- 效果仍只有 `cultivation_delta`，其他效果键会被拒绝。核心结算已支持 `move`，加载器尚未接受。
- `time_slots` 已由核心 `is_seed_eligible` 读取。空表示不限制；非空时必须命中本年时段。
- 第 3、6、10 年核心只锁定当年灵潮。调用方传入的插件事件这一年不会被抽中，也没有被删除，下一年恢复。
- `conditions` 尚未开放（核心筛选器对非空条件一律排除）。
- 人物插件的私有状态、行动、展示与关系事件门槛见第 12 节。

## 11. 启用与禁用（M4）

插件根目录的 `plugins.toml` 提供开发或开局默认配置。

```toml
# plugins/plugins.toml
enabled = ["official-example"]
```

- 文件不存在或没有 `enabled` 键：全部启用。
- `enabled = []`：一个都不启用。
- 启用名单中没有对应目录的 ID 记入 `registry.missing`，按 ID 排序。目录存在但校验失败时记入 `registry.errors`。其他插件照常加载。
- 被禁用的插件不加载、不校验，不会出现在 `registry.plugins` / `registry.events`，而是记在 `registry.disabled`。

调用方式（v1、v2 一致）：

```python
from pathlib import Path

from xianwen.plugins import load_seed_plugins

registry = load_seed_plugins(Path("plugins"))  # 读 plugins/plugins.toml
registry = load_seed_plugins(  # 显式覆盖文件
    Path("plugins"),
    enabled=frozenset({"official-example"}),
)
registry = load_seed_plugins(Path("plugins"), enabled=frozenset())  # 全部禁用
```

配置有未知字段或 `enabled` 格式非法时抛 `PluginConfigError`。列表元素必须符合 `^[a-z][a-z0-9-]*$`，保留 ID `base` 不可用。

新版宿主在开局锁定玩家选定的名单，局内无开关。宿主通过显式 `enabled` 传入本局名单，读档时按存档的插件 ID 恢复名单。仅安装包 `version` 变化时，只要 `api_version` 和 `state_schema` 匹配且进度有效，就保留进度并使用当前安装包。 宿主可用 `missing` 提示开局名单的拼写错误，恢复时跳过缺失或不兼容插件并保留名单与进度。读档版本比对、缺失插件进度留档和恢复由 B3、D3 实现。加载器筛选可用于 PR #4 用例 2（禁用排除），用例 4（存档恢复）仍依赖新版存档。 [存档兼容规则](plugin-person-spi.md)

## 12. 人物插件交互（评审稿）

人物、面板、交谈行动和私有状态的声明见 [人物插件 SPI 草案](plugin-person-spi.md)。v2 加载器支持成对读取 `content/people.json` 和根目录 `ui.json`，并继续按第 10 节注册种子事件。文档提供阿岚样例与宿主查询方式。

任务平台支持字符串阶段、布尔领取标记、年份与好感门槛，并允许提交一次修为奖励。关系达标的后续事件先在 `content/events.toml` 登记，再由 `people.json` 的 `event_gates` 声明门槛。 [任务声明字段](plugin-person-spi.md#任务奖励和后续事件)

### 阿岚示例升级与已锁定存档（PR48）

本次为 `alan-example.herb_talk` 补上 `character_ids = ["alan-example.alan"]`。人物引用属于可信事件内容，参与完整种子指纹计算，即使选项效果和插件版本没有变化，旧档锁定的指纹仍会与新版不符。这是预期的安全拒绝，不自动替换锁定规则、不清除 pending，也不从旧展示文字重建结算效果。

- 升级前先备份本地存档及当前插件目录。若存档正锁定旧版 herb_talk，请先使用原版插件完成该回合，再替换新版插件。
- 若已升级并收到 HTTP 409“当前事件的插件内容已改变”，保留原存档，恢复锁定时的完整插件目录，重新载入并完成该回合，然后再升级。只改版本号或手工修改存档指纹不能解决规则不一致。
- 无法恢复原版插件时，请保留旧档并另开新局；不提供绕过锁定校验的迁移。
- 未锁定该旧事件的存档可沿用原有兼容检查；无 pending 时，下次年度准备会补登记公开人物。登记不代表已经遇见。

专项回归覆盖：旧版真实阿岚事件锁定→补人物引用→核心拒绝结算与 Web resume/choice 返回 409 且状态不变→恢复原版插件继续结算→升级后 next 正常并登记人物。真实 DeepSeek 的人物复用与剧情承接仍待试玩。

## 13. 地图插件（评审稿，2026-12-05）

地图插件只声明“在哪里放一块从核心读数据的面板”，不自带地点、不写状态。它因此是最小插件：目录里可以只有两个文件。

```text
plugins/<plugin-id>/
├── plugin.toml
└── ui.json            # panel.kind = "map_view"
```

`content/events.toml` 和 `content/people.json` 都可以不存在。反过来，只声明地图面板的插件不能再带 `people.json`：一个人物面板配不了两块不同来源的面板。

### 13.1 ui.json

除 `panel` 外与人物插件完全相同（`plugin_id`、`plugin_version` 必须与 `plugin.toml` 一致，`api_version = "2"`，`entry.slot = "game.navigation"`）。

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `panel.id` | 字符串 | 必须等于 `entry.id`。 |
| `panel.title` | 字符串 | 面板标题。 |
| `panel.kind` | 字符串 | 固定 `"map_view"`。 |
| `panel.data_source` | 字符串 | 必须显式写 `"map"`：声明这块面板的数据来自地图，不是插件私有状态。 |
| `panel.locations_key` | 字符串 | 默认 `"locations"`；宿主把地点列表放在这个键下。 |
| `panel.current_key` | 字符串 | 默认 `"current_location_id"`；宿主把当前位置 ID 放在这个键下。 |
| `panel.blocked_key` | 字符串 | 默认 `"blocked_reason"`；整块地图的封锁原因，空字符串表示可以动身。 |
| `panel.move.id` | 字符串 | 移动按钮 ID，也是移动请求里的 `action_id`。 |
| `panel.move.label` | 字符串 | 按钮文案，例如“前往”。 |
| `panel.move.result_text` | 字符串 | 可选。只允许 `{from_name}`、`{to_name}` 两个占位符。 |

```json
{
  "plugin_id": "map-example",
  "plugin_version": "0.1.0",
  "api_version": "2",
  "entry": { "id": "world_map", "label": "舆图", "slot": "game.navigation", "order": 30 },
  "panel": {
    "id": "world_map",
    "title": "山河舆图",
    "kind": "map_view",
    "data_source": "map",
    "locations_key": "locations",
    "current_key": "current_location_id",
    "blocked_key": "blocked_reason",
    "move": { "id": "move", "label": "前往", "result_text": "你从{from_name}动身，前往{to_name}。" }
  }
}
```

完整可运行样例：`examples/map-example/`。复制成 `plugins/map-example` 即可在本局勾选“山河舆图”。

### 13.2 插件不拥有的东西

- **地点表**：地点只来自核心（基础地点加本局已登记地点）。面板声明里出现 `locations` 之类的表会被拒绝。
- **当前位置与版本**：由宿主读取 `GameState`，插件拿不到写入口。
- **移动规则**：路线、旅费、邻接限制本轮都不存在；前往任何已登记地点都由核心判定是否允许。

### 13.3 宿主投影（宿主填数据，插件只提供键名）

```json
{
  "plugin_id": "map-example",
  "panel_id": "world_map",
  "data_source": "map",
  "title": "山河舆图",
  "state_version": 12,
  "current_location_id": "base.village",
  "locations": [
    {
      "id": "base.secret_realm",
      "name": "落霞古涧",
      "description": "",
      "is_current": false,
      "can_move_to": true,
      "reason": ""
    }
  ],
  "blocked_reason": "",
  "move": { "id": "move", "label": "前往", "enabled": true, "reason": "" }
}
```

不可移动时 `can_move_to = false` 并给出 `reason`，文案直接沿用核心：本局已结束（“本局已结束，不能移动。”）、当前事件未结算（“请先完成当前事件，再前往其他地点。”）、或已在该地（“你已经在此地。”）。`blocked_reason` 非空时整块地图禁用，宿主只允许查看。

### 13.4 移动请求与错误

Web 复用 `POST /game/plugins/actions`，请求仍为 `{save, request}`。其中 `request.target_id` 是地点 ID。宿主根据面板声明分派到地图，并把目标字段映射为下方 Python 接口的 `target_location_id`。

```json
{
  "plugin_id": "map-example",
  "panel_id": "world_map",
  "action_id": "move",
  "target_location_id": "base.secret_realm",
  "expected_version": 12
}
```

宿主校验后调用核心移动入口 `move_player(state, target_location_id, *, expected_version) -> MapMoveResult`（PR39），平台只取其中的 `state` 再重新投影面板；插件不参与状态提交。失败码（`MapMoveError.code`）：

| code | 含义 |
| --- | --- |
| `stale_version` | `expected_version` 不是当前版本，重新打开地图。 |
| `turn_pending` | 请先完成当前事件，再前往其他地点。 |
| `game_ended` | 本局已结束，不能移动。 |
| `invalid_action` | 面板没有这个移动按钮。 |
| `invalid_target` | 目标不是已登记地点。 |
| `already_there` | 你已经在此地。 |
| `map_unavailable` | 核心还没有 `move_player`（PR39 未合并），状态不变。 |
| `move_failed` | 核心拒绝或返回的快照不符合契约（版本 +1、年份回合不变、位置到达）。 |

面板查询失败沿用人物面板的 `PluginPanelError`：`plugin_unavailable`（含 `not_enabled` / `missing` / `incompatible`）、`invalid_panel`。

### 13.5 版本与兼容

- `api_version = "2"`，与人物插件同一套加载器、同一份启动名单。
- 现有人物插件与纯事件插件不受影响：`LoadedSeedPlugin.person` 语义不变，地图插件写入新字段 `map_plugin`。
- 地图插件不写 `plugin_states`，因此不需要 `state_schema`；存档里的插件条目仍按安装版本记录。
