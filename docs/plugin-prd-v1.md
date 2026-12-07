# 插件平台 v1 设计与 SPI 草案

- 状态：草案，2026-11-30，待 A、C、D 评审后冻结
- 维护：B（插件平台）
- 配套文档：`docs/plugin-spec.md`（作者向格式说明）、`docs/契约文档.md`（数据契约）
- 代码：`src/xianwen/plugins/`

## 0. 一句话

插件只报价数据和受限效果提案；核心负责校验、分配正式 ID、登记并应用；宿主负责调用时序、失败隔离和存档。

## 1. 范围

课程要求：一种扩展机制，以及一个由非核心成员开发的独立扩展。v1 的四类 SPI 按 M1–M4 分批落地：

- v1 做：内容注册、玩家交互、回合观察与提案、私有状态与结构化展示、单插件故障隔离。
- v1 不做：执行插件自带的 Python 代码（只读 TOML）、热更新、插件 HTML/JS、插件直接改状态。

## 2. 两代运行环境

| `api_version` | 目标 | 编译产物 | 状态 |
| --- | --- | --- | --- |
| `"1"` | legacy 回合（当前 Web） | `core.legacy.models.Event` | 已合并 |
| `"2"` | 新 `GameState` 种子回合 | `core.events.seed.SeedEvent` | 本 PR 原型 |

同一份插件目录、同一套 TOML；`api_version` 决定编译目标。`"1"` 已冻结，不再加字段；新能力只加在 `"2"`。

`"2"` 相对 `"1"` 新增的可选事件字段：`category`、`weight`、`tags`、`location_ids`、`time_slots`、`character_ids`、`required_state`。效果暂时仍只有 `cultivation_delta`。`time_slots` 已由核心 `is_seed_eligible` 读取。第 3、6、10 年核心只锁定当年灵潮，调用方传入的插件事件这一年不会被抽中，下一年恢复。插件效果加载器仍只接受 `cultivation_delta`。

## 3. 四类 SPI

人物交谈是交互、私有状态和结构化展示的首个联调用例。字段级契约和阿岚样例见 [人物插件 SPI 草案](plugin-person-spi.md)。

### 3.1 内容注册（M1，已实现）

- 输入：`plugin.toml` + `content/events.toml`。
- 输出：`LoadedSeedPlugin`，其中每个事件是可信 `SeedEvent`。
- 宿主：启动或新局时调用 `load_seed_plugins(root)`（默认读取 `root/plugins.toml` 的 `enabled` 列表）；把 `(*BASE_SEEDS, *registry.events)` 作为 `prepare_turn(state, rng, seeds=...)` 的候选池。
- 校验：插件 ID 命名空间、2–4 个选项、效果白名单、权重非负、`required_state` 范围、未知字段拒绝。
- 失败：抛 `PluginLoadError`，整插件拒绝；其他插件与基础内容继续。
- 现状：`src/xianwen/plugins/seed_loader.py`、`seed_registry.py`，6 条单测。

### 3.2 玩家交互（M3）

- 插件声明 action：`id`、适用条件（只读投影）、参数 schema、`StandardEffect` 提案。
- 宿主校验 action 当前是否可用，再统一结算；插件不接触 `GameState`。
- 输出：展示文本 + 效果提案；失败时该 action 不可用或回退后备文本，不中断回合。

### 3.3 回合观察与提案（M2）

- 插件读取公开只读投影（`PlayerState` / `WorldSnapshot` 的公开子集），返回候选 `SeedEvent` 或 `StandardEffect` 提案。
- 宿主决定调用顺序（按插件 ID）、每次预算、随机源（复用 `make_turn_rng`）和失败处理。
- 失败：跳过该提案并记录错误，本回合继续。

### 3.4 私有状态与展示（M2 / M4）

- 存储：`WorldSnapshot.dynamic.plugin_states`（`PluginStateRecord`：`plugin_id`、`key`、JSON scalar）。
- 读写：结算后写、准备前读；只允许本插件命名空间，不得写玩家或世界权威字段。
- 展示：宿主已能从人物声明与当前快照生成结构化面板，D 负责接入 Web 并渲染纯文本与通用组件。 [人物插件 SPI](plugin-person-spi.md)
- 地图面板：同一套 `ui.json` 用 `kind = "map_view"` + `data_source = "map"` 声明；地点、当前位置和不可移动原因由宿主从核心读取，插件不带地点表。移动由宿主调用核心入口，平台只做前置复核与结果契约校验。 [插件契约第 13 节](plugin-spec.md#13-地图插件评审稿2026-12-05)
- 读档时按接口与进度结构版本判断兼容。安装包版本变化可以保留原进度。插件不可用时保留存档进度，基础内容继续。 [存档兼容规则](plugin-person-spi.md)

### 3.5 启用与禁用（M4，已实现配置）

- 配置：插件根目录的 `plugins.toml` 写 `enabled = ["official-example"]`；文件不存在或没有 `enabled` 键时全部启用，`enabled = []` 表示一个都不启用。
- 调用：`load_seed_plugins(root)` 自动读配置；`load_seed_plugins(root, enabled=frozenset({...}))` 覆盖文件。v1 的 `load_plugins` 同理。
- 结果：被禁用的插件不加载、不校验，记在 `registry.disabled`，不会进 `errors`，也不会进 `registry.events`。
- 缺失：启用列表中没有对应目录的 ID 记入 `registry.missing`，存在但加载失败的目录记入 `registry.errors`。
- 失败：配置含未知字段、`enabled` 不是列表或含非法插件 ID 时抛 `PluginConfigError`。
- 新版宿主开局锁定名单、恢复时使用存档名单，显式传入 `enabled`。版本比对及进度留档由 B3、D3 实现。

## 4. 调用时序

```text
启动/新局
  1. load_seed_plugins(plugins_dir) -> registry
  2. prepare_turn(state, rng, seeds=(*BASE_SEEDS, *registry.events))   # M1
  3. 核心筛选并锁定本回合
  4. 插件提案：读私有状态与投影，追加候选/效果                      # M2

玩家选择
  5. submit_choice
  6. 核心校验并应用 StandardEffect
  7. 插件结算观察；只提案，不写状态                                 # M3
  8. 核心提交新快照；持久层保存 plugin_states、plugin_versions      # M2 + D
```

## 5. 版本、ID 与冲突

- 插件 ID：`^[a-z][a-z0-9-]*$`，不能是 `base`；目录名必须等于 ID。
- 事件 ID：`<plugin-id>.<事件名>`；选项 ID 只需事件内唯一。
- `api_version` 表示不兼容的契约代际；新增效果或调用时序必须升版本，不原地加字段。
- 重复：插件 ID 重复时后加载者被拒绝；同一插件内事件 ID 重复拒绝整个插件。
- 禁用：宿主不加载该目录；运行期异常时本回合禁用该插件。

## 6. 效果白名单与核心边界

- 当前 `apply_seed_choice` 只接受 `cultivation_delta`，未知效果 fail closed。
- 新增效果流程：A 定义 `StandardEffect` 类型、校验和数值范围并加测试；B 在加载器白名单加键；插件使用新的 `api_version`。
- 插件不得提交 `StateTransition`、`PlayerState` 或 `WorldSnapshot`。

## 7. 验收口径

| 验收项 | 验证方式 |
| --- | --- |
| C 只靠公开接口做有状态插件 | 启用后对话/好感/任务可玩；禁用后玩法明显不同 |
| 接入插件不改 `core/` | 插件 PR 只动 `plugins/` 与测试 |
| 单插件故障隔离 | 坏插件不影响基础事件（已有测试） |
| 冲突与恢复 | 重复 ID、版本不符、刷新恢复都有测试 |
| 数据边界 | 插件只写 `plugin_states`；效果经核心校验 |
| 地图插件可以没有事件和人物 | `ui.json` 只有 `map_view` 面板即可加载并出现在导航里（`tests/unit/test_map_plugin_contract.py`） |
| 地图数据只来自核心 | 面板投影读核心 `get_map_view`（只遍历 `dynamic.locations`）；插件声明里出现地点表即拒绝 |
| 移动只走核心 | 插件平台不构造 `GameState`；核心缺入口时 `map_unavailable` 且状态不变 |
| 人物插件保持兼容 | `plugins/` 下阿岚与 official-example 仍按原格式加载，`person` 语义不变 |

C 的 5 条集成测试（PR #4）对应关系：

1. 启用后注册 → M1 可启用。
2. 禁用后不出现 → M4 配置已实现，可用 `enabled=frozenset()` 或 `plugins.toml` 验证。
3. 插件事件完成状态迁移 → M1 可启用，当前仅 `cultivation_delta`。
4. 存档恢复 → 依赖 M2 与 D 的存档迁移。
5. 坏插件不影响基础事件 → M1 可启用。

## 8. 里程碑

| 阶段 | 内容 | 依赖 |
| --- | --- | --- |
| M1 | 内容注册 v2（本 PR） | 无 |
| M2 | 私有状态 + 回合提案 | A 的 `StandardEffect` 扩展、D 的存档 |
| M3 | 玩家交互 | M2、A 的结算入口 |
| M4 | 启用/禁用配置（已实现） + 展示（D 的页面） | D 的页面 |
| M5 | 冻结 v2 契约，更新三份文档 | M1–M4 |

## 9. 待确认

- A：`StandardEffect` 扩展清单和数值范围；`prepare_turn` 是否需要独立的插件种子来源参数（现在由调用方拼 `seeds`）。
- C：v2 事件格式是否足够表达人物、好感度和任务链。
- D：展示字段、存档中的 `plugin_states` / `plugin_versions`（静态默认配置为 `plugins/plugins.toml`，开局和读档由宿主显式传入名单）。

## 10. 本 PR 的范围

M1 内容注册已合入；本 PR 追加 M4 的启用/禁用配置（`plugins.toml`、`load_seed_plugins(..., enabled=...)`、`registry.disabled`）和对应测试、文档；不改 `core/`、不改 Web、不改存档。
