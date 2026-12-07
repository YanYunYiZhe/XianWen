# alan-example 山间人情（C 侧正式人物插件）

课程大作业《XianWen 修仙文字游戏》插件扩展的 **C1 交付**：一个可被宿主加载的
`api_version = "2"` 人物插件，声明人物入口、列表/详情面板、好感字段与交谈按钮。

- 插件 id：`alan-example`（目录名必须与 id 一致）
- 人物：`alan-example.alan`（阿岚，青石村口的采药人，`base.village`）
- 面板：`game.navigation` 顶栏入口「人物系统」→ `list_detail` 面板，好感 meter（0–5）
- 行动：`talk` 交谈按钮，声明地点 / 本年重复 / 好感上限三类条件与好感 +1、记录本年交谈两项更新

## 目录结构

```
plugins/alan-example/
├── plugin.toml            # 插件清单（id/name/version/api_version=2）
├── ui.json                # 人物入口与面板/按钮的 UI 声明（#14 人物 SPI）
├── content/
│   ├── people.json         # 人物、默认状态、交谈条件与更新
│   └── events.toml        # v2 种子事件（交谈叙事，2 个选项，cultivation_delta）
├── docs/
│   └── C2-任务链完整设计与测试预期.md  # C2 任务链设计与 T1–T8 测试预期（后续阶段）
└── README.md
```

## 加载与测试

宿主默认从仓库根 `plugins/` 扫描 v2 插件；`plugins/plugins.toml` 不存在时默认全部启用
（见 `src/xianwen/plugins/config.py`）。

```bash
# 仓库根目录，Python 3.12
PYTHONPATH=src python3 -m pytest tests/integration/test_alan_example_plugin.py -q
PYTHONPATH=src python3 -m pytest tests/ -q
```

Web 侧可用 `XIANWEN_PLUGIN_ROOT=plugins` 启动后，在顶栏「人物系统」打开面板；
`tests/integration/test_alan_example_plugin.py` 同时覆盖加载、导航、面板只读投影、
按钮可用性与 Web 渲染。

## C2 任务链（0.2.0 起）

| 环节 | 行动 / 事件 | 条件 | 效果 |
| --- | --- | --- | --- |
| 接委托 | `accept_quest` | 在青石村口、好感 ≥ 3、`quest_status == 未接下` | `quest_status=accepted`，记录 `quest_accepted_year` |
| 交药篓 | `deliver_herb` | 在青石村口、`reward_claimed == false`、`quest_status == 已接下`、`year_gte 4` | `quest_status=已完成`、`reward_claimed=true`、修为 +2（一次性） |
| 关系事件 | `alan-example.trust_bond` | 门控：`quest_status == 已完成` 且好感 ≥ 4 | 两选项，`accept_teaching` 修为 +2 / `decline` 0 |
| 终局收束 | `alan-example.final_bond` | `required_state = { min_year = 9 }`、在青石村口 | 两选项，`walk_together` 修为 +3 / `part_at_gate` +1 |

**终局收束放在第 9 年，不是第 10 年**：核心把第 3、6、10 年留给灵潮事件
（`base_content.py::TIDE_BY_YEAR`），`prepare_turn` 在灵潮年只锁定当年那条主线事件、完全忽略候选池，
插件事件进不了第 10 年的候选。所以人物收束只能落在最后一个自由年份，`min_year = 9`。
真正改变终局画面/结局分支仍需 A/B 开放结局 SPI，本插件不做这件事——结局 id 永远由核心按修为判定。

好感只由 `talk` 增长（它带 `affinity < 5` 守卫，天然不会溢出）；任务行动**不加好感**——
`increment_int` 没有 clamp，好感满 5 再 +1 会让 `_progress_compatible` 判插件不兼容、入口消失。

新增私有字段：`quest_status`(str，取值 未接下 / 已接下 / 已完成)、`quest_accepted_year`(int)、`delivered_year`(int)、`reward_claimed`(bool)。
因字段集变化，`plugin_version` 升到 `0.2.0`、`state_schema` 升到 `2`：旧存档（schema 1）会按
`web/plugins.py::_compatible` 判为不兼容，该插件在旧档里跳过注册、基础游戏照常继续（设计如此，不做静默迁移）。

## 作者须知（给后续改这个插件的人）

- **不要原地改已有 `event_id` 的奖励或结果文本。** 宿主的年度待选把 effect 按 `event_id` 在提交时重读
  （#34 的 P1 已记录该缺陷）；在 0.2.0→0.2.1 这种状态下原地调数值，会让已锁定的旧回合结算出新数字。
  要调奖励就新增事件 id，或随 `api_version`/`plugin_version` 一起升级。
- 人物行动的 `standard_effects` 走 `CultivationReward`，`amount` 上限为 2（`ge=1, le=2`）。想要一次给更多，
  只能拆成多个行动或事件，不能声明 3。
- `tests/fixtures/plugins/alan-example` 是本插件的副本；改正式内容时同步夹具，否则夹具用例会静默停在旧语义。

## 边界与后续接线

- 本插件**只声明**入口/面板/字段/按钮与行动的条件、更新；不修改 `core/`，也不写宿主专用页面。
- 面板查询 `read_person_panel` 为只读投影。交谈行动的核心校验与插件状态原子提交契约已随
  [#18](https://github.com/YanYunYiZhe/XianWen/pull/18)（人物交谈校验与私有状态变更）与
  [#20](https://github.com/YanYunYiZhe/XianWen/pull/20)（通用插件状态提交）合入 `develop`；
  端到端「交谈 → 好感 +1 → 刷新恢复」仍待 **Web 交谈 POST 路由**与**插件存档恢复接线**
  （存档嵌套信封 ↔ 插件状态 record 映射）就绪后，在 `tests/integration/` 补用例。
- 任务链、奖励、关系触发后续事件与终局收束都属于 **C2**；完整脚本、数值建议与 T1–T8 测试预期见
  [docs/C2-任务链完整设计与测试预期.md](docs/C2-任务链完整设计与测试预期.md)。
  任务行动、`trust_bond` 与 `final_bond` 均已落地并有集成测试（`tests/integration/test_alan_example_plugin.py`）。
- `tests/fixtures/plugins/alan-example` 是给宿主接线用的**精简副本**（文案与事件数都更少），
  不同步正式内容；改正式插件时不需要动它，动它时也不要指望它替正式内容做回归。
