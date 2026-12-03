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

## 边界与后续接线

- 本插件**只声明**入口/面板/字段/按钮与行动的条件、更新；不修改 `core/`，也不写宿主专用页面。
- 面板查询 `read_person_panel` 为只读投影。交谈行动的核心校验与插件状态原子提交契约已随
  [#18](https://github.com/YanYunYiZhe/XianWen/pull/18)（人物交谈校验与私有状态变更）与
  [#20](https://github.com/YanYunYiZhe/XianWen/pull/20)（通用插件状态提交）合入 `develop`；
  端到端「交谈 → 好感 +1 → 刷新恢复」仍待 **Web 交谈 POST 路由**与**插件存档恢复接线**
  （存档嵌套信封 ↔ 插件状态 record 映射）就绪后，在 `tests/integration/` 补用例。
- 任务链、奖励、关系触发后续事件与结局收束属于 **C2**；完整脚本、数值建议与 T1–T8 测试预期见
  [docs/C2-任务链完整设计与测试预期.md](docs/C2-任务链完整设计与测试预期.md)，
  运行时落地待 Web/存档接线与第二轮任务/奖励 SPI 冻结后以独立 PR 推进。
