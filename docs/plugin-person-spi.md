# 人物插件 SPI 草案

B1 评审修订稿，供 A 确认核心提交边界、C 编写人物插件、D 实现通用渲染与存档。本文定义首轮交谈（C1）与任务链（C2）的契约。v2 加载器、宿主面板查询、`/game/panel` 与 `/game/plugins/actions` 的 HTTP 路由、行动写入和新版读写档均已落地；C2 的任务字段与关系事件门控随 `alan-example` 0.2.0 实装。

[阿岚 JSON 样例](examples/alan-plugin-spi.json) 包含声明、面板、行动请求、响应业务字段及存档片段。D 可以用 `ui` 与 `panel_before` 渲染首屏。`talk_success` 用于面板和表单的测试，完整 HTTP 响应另含 Web 生成的 `save` 字段。`annual_form_after_talk.expected_version` 演示 D 应替换的年度表单版本，`http_status_examples` 给出常见示例响应的 HTTP 状态。

样例已同步到 `0.2.0` / `state_schema = 2`：`people` 与 `ui` 取自 `plugins/alan-example/` 的实际声明，`panel_before` 与 `talk_success.view` 由当前代码投影生成，`save_fragment` 的四个任务字段与 `talk_success.view` 描述同一份状态。样例里的 `event_gates` 留空（只保留 `meet` 事件），关系事件门控的完整写法见 `plugins/alan-example/content/people.json`。该 JSON 同时是 `tests/unit/test_person_plugin.py` 与 `tests/integration/test_web_panel.py` 的回归夹具。

## 1. 插件作者提供的文件

- 正式插件示例以 `plugins/alan-example/` 为目录，清单 ID 为 `alan-example`，人物 ID 为 `alan-example.alan`。该示例当前为 `version = "0.2.0"`、`state_schema = 2`（C1 首版为 `0.1.0` / `1`）。
- 根目录 `plugin.toml` 沿用 v2 的 `[plugin]` 四个字段，`api_version = "2"`。`content/events.toml` 沿用已有的种子事件格式，当前加载器要求至少一个合法事件。 [插件作者说明](plugin-spec.md)
- `content/people.json` 使用样例的 `people` 对象。`state_schema` 是私有进度的正整数版本。顶层 `state_defaults` 声明每个人物的初始字段及类型；`characters[].state_defaults` 可覆盖同名同类型字段，禁止新增键。默认值只用于新建进度，恢复已有进度时按其存档版本校验。把结构版本从 `1` 提到 `2` 后，未提供迁移规则的旧档按「保留原档条目、隐藏插件入口」处理，不静默降级。
- `ui.json` 位于插件根目录，使用样例的 `ui` 对象。UI 由此文件声明。`plugin.toml` 保持原有清单字段。`entry.slot` 首版枚举为 `game.navigation`。`entry.order` 为可选非负整数，默认 `100`；同一 slot 按 `order` 升序，再按 `plugin_id`、`entry.id` 的字典序排序。
- `entry.id` 与 `panel.id` 一致。`list_detail` 按 `items_key` 读取列表，按 `primary_key`、`secondary_key` 和 `fields` 渲染选中人物的详情。字段支持 `text` 和 `meter`，`meter.max` 为正整数。`panel.actions[].id` 绑定本插件行动，`style` 取 `primary` 或 `secondary`。D 将所有声明文本按纯文本渲染。

B 负责校验清单和 UI 的 ID、版本一致性，以及字段类型、未知字段、重复 ID、未登记地点和无效引用。同名面板或行动可以出现在不同插件中，宿主通过插件 ID 区分。

宿主按本局显式名单调用 v2 加载器。两份人物声明都缺失时按事件插件处理；只提供一份或校验失败时，整个插件进入 `registry.errors`，包括该插件的事件。人物状态字段支持整数、字符串和布尔值，公开文本字段为 `name`、`subtitle`、`location_name`、`quest_status`，公开数值字段为 `affinity`。场景通过 `location_ids` 提供当局已登记地点集合，省略时使用基础地点。

C1 可声明 `{ "key": "location_name", "label": "地点", "kind": "text" }`。宿主从本局已登记的地点读取显示名，前端直接渲染。C2 可声明 `{ "key": "quest_status", "label": "任务状态", "kind": "text" }`。插件须在 `state_defaults` 声明字符串类型的 `quest_status`，面板直接展示当前值。平台不做枚举映射，取值由插件自定并原样显示；`alan-example` 0.2.0 使用中文 `未接下` / `已接下` / `已完成`，避免面板上出现裸英文。

### 交谈条件和变更

`target_ids` 限定行动对象。`at_target_location` 比较权威快照的 `player.location_id` 与该人物已登记的 `location_id`。移动由核心结算，面板查询和行动提交都重新读取移动后的地点。`state_year_ne` 比较目标人物的 `talked_year` 和核心年份，`state_int_lt` 检查整数状态低于阈值。按声明顺序短路，面板禁用的 `reason` 与行动失败的 `message` 都来自首条未满足条件。阿岚的顺序是地点、本年是否已交谈、好感是否已满。

`increment_int` 增加目标人物的好感，`set_current_year` 将 `talked_year` 写成当前年份。初值 `talked_year = 0` 表示未交谈。B 依据声明计算变更，两项一起提交。年份字段由 `state_year_ne` 或 `set_current_year` 标识。同一个字段不能既作为年份，又作为可累加数值或公开的好感字段；加载时拒绝这种声明。`result_text` 是固定纯文本，花括号按普通字符展示。

### 任务奖励和后续事件

- 用 `state_int_gte`、`state_str_eq`、`state_bool_eq` 读取目标人物的整数、字符串和布尔字段，均须声明 `key`、`value` 与 `reason`。`year_gte` 直接比较核心年份，须声明正整数 `value` 和 `reason`。
- 用 `set_str` 和 `set_bool` 提交同类型字段的新值。`alan-example` 的任务链用四个字段承担：`quest_status`（字符串，`未接下` → `已接下` → `已完成`）、`quest_accepted_year`（整数，接委托那年的核心年份）、`delivered_year`（整数，交还药篓那年的核心年份）、`reward_claimed`（布尔，领取标记）。状态迁移只发生在这三个行动内：`accept_quest` 写 `已接下` 与当年年份，`deliver_herb` 写 `已完成`、当年年份与 `reward_claimed = true`。
- **`increment_int` 没有 clamp**。平台按声明的增量直接改值，越界后由存档校验按公开好感条 `meter.max` 判定不兼容，下次读档会隐藏插件入口。因此满好感时的行动不能无条件加好感：要么像 `talk` 那样先加 `state_int_lt` 守卫，要么完全不改好感。`deliver_herb` 采取后者——交付不加好感，好感上限由交谈维持。0.2.0 之前该行动带 `affinity +1`，满好感玩家交付后好感变 6、读档即不可用，已按此规则删除。
- 任务行动的条件顺序按「地点 → 领取标记 → 是否已接下 → 年份」排列，`deliver_herb` 即 `at_target_location` → `reward_claimed == false` → `quest_status == 已接下` → `year_gte 4`。这样重复交付先提示「谢礼已经收过了」，而不是先说年份不够。
- `standard_effects` 可以省略或为空。修为奖励示例为 `[{"effect_type": "cultivation_delta", "amount": 2}]`，每次行动最多一项，数额只接受整数 1 或 2。领奖条件必须检查领取标记为 `false`，同一个行动必须将该标记置为 `true`。该插件的其他行动也不得把领取标记重置。修为、任务阶段、领取标记与事件簿在同一次核心提交中生效。
- `people.json` 的可选 `event_gates` 由 `{event_id, target_id, conditions}` 组成，事件来自同插件的 `content/events.toml`，人物来自同插件声明，条件沿用行动语义。事件未结算且满足门槛时可传入核心候选池。留空则保留原事件行为。种子仍遵循地点、年份、权重和灵潮年规则，插件无法指定核心结局。

## 2. 宿主查询与 HTTP 接口

D 在宿主拿到当前 `GameState` 后可以直接调用以下查询。返回的面板符合下文 GET 响应，`PluginPanelError` 提供错误码和可选原因。面板只读核心快照，不更新年份或状态版本。

```python
from xianwen.plugins import list_plugin_ui, load_seed_plugins, read_person_panel

registry = load_seed_plugins(
    plugin_root,
    enabled=enabled_ids,
    location_ids=frozenset(place.id for place in state.world.dynamic.locations),
)
declarations = [ui.model_dump(mode="json") for ui in list_plugin_ui(registry)]
panel = read_person_panel(registry, state, "alan-example", "people")
```

人物私有进度由 `PluginStateRecord(plugin_id, key, value)` 提供，`key` 是 `<人物 ID>.<字段>`，例如 `alan-example.alan.talked_year`。缺少记录时使用声明初值。已有记录的类型无效时返回 `action_failed`。

### 宿主校验交谈

宿主用 `PersonActionRequest.model_validate(payload)` 解析 JSON，字段缺失、额外或类型错误交由 Web 映射为 `invalid_request`。调用 `prepare_person_action(registry, state, request)` 复核同一局的当前快照。交谈与面板共用状态解析、目标、地点和条件顺序。

函数返回 `PersonActionPlan(plugin_id, expected_version, updates, result_text, reward)`。`expected_version` 只表示提交前的快照版本，`updates` 是当前插件要提交的 `PluginStateRecord` 元组，`reward` 是可选的修为奖励提案。核心原子提交成功后，宿主才能返回结果并更新存档。函数失败抛出 `PluginActionError` 或 `PluginPanelError`，`GameState` 保持原样。计划可在同一旧快照上重复计算，实际提交时按当前版本阻止重放。

### 宿主执行交谈

D 的 POST 路由用 `execute_person_action(registry, current_state, request)` 校验请求并调用核心提交。返回的 `PersonActionResult` 包含候选新快照 `state`、从该快照投影的 `view` 和结果文字 `result_text`。Web 从 `result.state` 读取核心版本与锁定事件版本，并用它生成存档。核心拒绝过期版本时返回 `stale_version`，其他私有状态提交失败返回 `action_failed`。面板错误保留原错误码。

宿主须在同一局的串行提交边界中读取当前快照、执行行动、生成完整响应和存档，最后才接纳新状态。任一步失败时保留原快照。Web 生成存档和接纳状态属于宿主职责。

### HTTP 对接目标

面板和行动都通过宿主当前局上下文定位权威快照。D 在新建或继续游戏时绑定当前局，GET 不在 URL 传存档。版本检查、年度选择和插件行动使用同一份当前状态；浏览器提交的旧快照不得覆盖已提交结果。这个运行时接入属于 B2/D 联调。

- `GET /game/plugins/{plugin_id}/panels/{panel_id}` 返回 `200` 和面板。面板固定包含 `plugin_id`、`panel_id`、`state_version` 和声明的列表键。详情直接渲染该列表中已选人物，不另按 `target_id` 请求。B 只返回人物 `id`、声明引用且允许公开的显示字段和行动状态；`talked_year` 等私有字段不进入 view。要展示地点可用公开的 `subtitle`，或由宿主解析地点名称后作为声明的 `text` 字段返回，UI 无需解析 `location_id`。`actions` 按行动 ID 索引，`enabled` 为真时 `reason` 为 `null`。
- `POST /game/plugins/actions` 接收 JSON，其中 `plugin_id`、`panel_id`、`action_id`、`target_id`、`expected_version` 均必填。`expected_version` 来自面板的 `state_version`。B 校验本局启用、版本、面板与行动绑定、目标和条件。
- POST 成功返回 `200` 和 `ok: true`、`message`、`state_version`、`prepared_version`、`view`、`save`。`state_version` 取核心返回的 `GameState.world.core.state_version`，`prepared_version` 取同一快照的 `pending.prepared_version`，无锁定事件时为 `null`。`view` 用该快照投影，与 GET 面板同构，前端直接使用 POST 返回的面板即可。`save` 是同一快照生成的完整存档 JSON 字符串，用于更新年度表单和浏览器存档。宿主须先成功生成响应及存档，再以同一局的串行提交边界接纳新快照。
- GET 和 POST 失败都返回 JSON `{"ok": false, "code": "...", "message": "..."}`。`plugin_unavailable` 的响应可附 `reason`，取 `not_enabled`、`missing` 或 `incompatible`，分别表示本局未启用、目录缺失或不兼容。运行故障由 `action_failed` 返回，可附 `runtime_error`。本次失败不提交新状态。`stale_version` 时重新查询面板和当前年度表单，由玩家决定是否再提交。

HTTP 状态与错误码沿用已合入的 B1 契约。失败时使用下列状态与统一 JSON 错误信封。

- `400` `invalid_request`，请求缺少必填字段、类型错误或 JSON 无法解析。
- `404` `game_not_found`、`plugin_unavailable`、`invalid_panel`、`invalid_action`、`invalid_target`。不可用插件与未知面板使用不同错误码。
- `409` `stale_version`、`condition_not_met`、`game_ended`。
- `503` `action_failed`，插件行动或面板运行异常；面板运行异常可附 `reason: "runtime_error"`，隔离该插件的本回合处理。

### 交谈与已锁定的年度事件

A/B 已确认复用核心 `CoreWorldState.state_version` 作为唯一的并发版本。`expected_version`、面板 `state_version` 和成功响应 `state_version` 都引用它。`state_schema` 只描述存档格式。交谈成功只将核心状态版本增加一次，年份和回合不推进。A 需要提供核心提交入口，B 传入旧版本及已校验私有变更。

1. 核心在同一次提交里更新好感、`talked_year` 和状态版本。已有 `PendingTurn` 时，核心把 `prepared_version` 更新为同一个新版本，并保留事件 ID、展示文字、选项及伏笔绑定，不重新准备回合。没有锁定事件时仍保持无锁定事件。任一校验失败时整个快照不变。
2. D 成功后同时替换面板、年度表单的 `save` 和 `expected_version`。下一次年度提交使用原事件和选项、新 `save` 与新 `prepared_version`。两个写请求竞争同一版本时，在同一局的原子提交边界至多成功一个。旧表单不能用旧 `save` 重建当前局后继续写入。
3. 样例中交谈前 `state_version = prepared_version = 12`，交谈后两者均为 `13`。重放版本 `12` 的请求返回 `stale_version`；使用 `13` 再交谈返回 `condition_not_met`。任务奖励接入时，核心与插件进度也必须同一次提交。

## 3. 本局启用与存档

新游戏的勾选只作用于新局，开局即锁定名单。读档以存档名单为准，当前勾选或静态默认配置不会改变它。`plugin_state` 的键就是本局锁定名单，包括已启用但尚无进度的插件。显式空对象代表本局无插件。

`plugin_state[plugin_id]` 固定包含 `version`（安装包版本）、`api_version`（插件接口代际）、`state_schema`（插件私有进度结构版本）和 `character_state`（以人物 ID 为键的私有进度）。Web 读写使用这套嵌套格式，扁平 `PluginStateRecord` 只用于运行时。`plugin_versions` 保留为 Web 信封的兼容字段，写档时由 `plugin_state` 映射成 `{plugin_id: version}`。读档使用 `plugin_state`，兼容字段不得覆盖版本或补回启用项。既有两张空映射按无插件恢复。

B3 按存档中的插件 ID 找到当前安装包，按以下规则恢复。

- `version` 记录安装包版本。包版本变更时，只要 `api_version` 和 `state_schema` 相同且进度校验通过，就保留原进度，使用当前安装的插件。成功后的下一次保存写入当前安装包的 `version`，并更新兼容字段 `plugin_versions`。
- `api_version` 必须匹配。接口代际不同的插件本局暂不可用。
- `state_schema` 相同时，按当前声明校验进度。不同且 `api_version` 相同时，仅在有明确的迁移规则、迁移和校验均成功的情况下恢复。

插件缺失、进度非法或版本不兼容时，保留原名单、版本和进度并标记插件不可用，基础游戏继续。恢复成功时，Web 将通过校验的私有进度还原为核心的 `PluginStateRecord`。运行时用核心状态计算面板，按宿主通过兼容校验后的当前安装声明返回入口；Web 直接渲染这些入口。写档从同一快照生成信封，读档用 `plugin_state` 还原私有进度。B3/D3 实现兼容校验、迁移和读档提示。

例如，存档是 `version = "0.1.0"`、`api_version = "2"`、`state_schema = 1`。安装包升级到 `"0.2.0"`，接口和进度版本不变且进度有效时，恢复原好感与交谈记录，再写档记录 `"0.2.0"`。若接口改为 `"3"`，或进度版本改为 `2` 且无相应迁移，保留原档条目并隐藏插件入口。

### 运行时记录与存档的映射

- **写档**：先按 `PluginStateRecord.plugin_id` 分组，再将 `key` 按最后一个点拆为人物 ID 与字段名。例如 `("alan-example", "alan-example.alan.talked_year", 2)` 写入 `plugin_state["alan-example"].character_state["alan-example.alan"]["talked_year"] = 2`。宿主用锁定名单确保尚无记录的启用插件也写入条目。
- **读档**：B3 按条目校验已安装插件的 `api_version` 和 `state_schema`；需要迁移时先迁移，再按声明校验人物、字段和值。通过后 D3 拼接 `<人物 ID>.<字段>` 还原记录，替换该插件在核心快照中的记录；该插件不可用时保留原存档条目，仅已通过校验的插件能提供面板和行动。
- **来源**：存档的嵌套 `plugin_state` 是恢复插件进度的输入；旧的扁平投影与 `plugin_versions` 不再作为独立来源。读档得到的核心快照用于面板查询，下一次写档再从提交后的快照投影。

## 4. 联调分工

1. A 提供核心提交入口。B 传插件 ID、预期核心版本和键值变更；核心校验命名空间和版本，保留其他键，一次提交并同步原年度事件版本。交谈的变更没有核心奖励，C2 的奖励再走受限效果。
2. B 已通过 `execute_person_action` 接入核心提交入口，D 的 POST 路由调用它。Web 使用同一错误信封。请求校验失败转 `invalid_request`，`PluginActionError` 和 `PluginPanelError` 都从异常读取 `code` 和消息，只有异常提供 `reason` 时附加该字段，再用第 2 节映射 HTTP 状态。前置检查的结束、目标无效等使用宿主文案，声明条件失败使用声明文案。
3. D 按第 3 节接存档和继续游戏，C 共同验收重放、并发与刷新恢复，首轮通过后再联调任务状态与奖励。

## 5. 第一轮联调验收

1. 第二年在青石村口打开阿岚面板，看到好感 `2/5` 和可用的交谈按钮。启用列表为空或插件不兼容时隐藏入口，直接请求面板返回规定错误。
2. 交谈后看到好感 `3/5`、按钮禁用及原因。同版本重复提交和旧版本重放均无法多加好感。按返回的版本及存档继续提交原年度选项，核心成功结算。
3. 刷新继续后恢复好感和本年交谈记录；新游戏的勾选变化不影响原存档。模拟缺失或版本不匹配时，验证旧进度仍可保存且基础游戏继续。
4. A 复核原子提交，C 按样例编写人物，D 按 GET 和 POST 接通用渲染与回合表单。第一轮跑通后排任务、奖励和后续事件的联调。

### 第二轮（C2，已随 0.2.0 实装）

5. 好感达到 `3` 后在青石村口看到可用的「接下委托」；接下后状态列显示 `已接下`，同年再点提示「委托已经接下，不必再问。」。
6. 推进到第四年秋后回到村口点「交还药篓」：修为 `+2`、状态变 `已完成`、谢礼只能领一次（再点提示「这趟采药的谢礼已经收过了。」）；未到年份时提示「紫芝要到第四年秋后才长成。」。
7. 关系事件门控：`trust_bond` 在「托付已了结且好感 ≥4」后才进候选池，未完成时不出现。
8. 满好感回归点：`5/5` 时交付，好感保持 `5`、修为照常 `+2`，读档后插件仍兼容、入口不消失。
