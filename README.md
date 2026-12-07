# 仙闻 · XianWen

单人中文修仙文字游戏。玩家在浏览器中选择行动，经历十个年度回合，由核心代码结算修为、地点、事件簿与结局；可选模型生成叙事和内容提案，所有持久化内容都须经过核心校验、分配正式 ID 并保存。

仓库：[YanYunYiZhe/XianWen](https://github.com/YanYunYiZhe/XianWen)。可公开访问的源码、PR 和 CI 是协作核验入口；日常集成分支为 `develop`。

## 用户、场景与范围

面向希望体验短篇修仙剧情的玩家：新游戏 → 查看事件 → 选择选项 → 核心结算并展示实际变化 → 保存/继续 → 十年后进入结局。验收时应能无 Key 重复跑通，非法输入有错误提示，刷新后恢复同一待选回合。

| 能力 | 当前实现 |
| --- | --- |
| 核心基础玩法 | 十回合、入门/碌碌两个基础结局、地点与世界线、事件簿、确定性后备文本 |
| 人物独立扩展 | `alan-example`：交谈、好感、采药委托、一次性奖励、关系事件与人物收束 |
| 地图独立扩展 | `map-example`：声明舆图入口，读取核心地点并受控移动，移动不推进年度 |
| 事件扩展 | `official-example`：不声明面板也能注册额外事件 |
| 可选 AI | 固定 DeepSeek 预设、受控提案与正式 ID 登记、预算限制、非法输出/超时后备 |
| 存档 | 浏览器 `localStorage`，恢复玩家状态、生成内容、事件簿、插件进度和用量 |

本次不做账号、云存档、多人、自由文字行动、复杂战斗、插件市场、热加载或多模型管理。详细项目承诺与已知限制见 [PRD](docs/prd-v1.md) 和本文末尾。

## 快速开始

环境：Python 3.12+、[uv](https://docs.astral.sh/uv/)、现代浏览器。以下命令均在**包含 `pyproject.toml` 的工程根目录**执行；PowerShell、Bash 均可运行本段命令。

```sh
uv python install 3.12
uv sync --frozen --python 3.12
uv run uvicorn xianwen.main:app --host 127.0.0.1 --port 8000
```

已安装 Python 3.12 时可省略第一条。首次安装依赖需要访问锁文件配置的包源；安装成功后，无 Key 游戏及自动化测试不需要模型网络。

打开 <http://127.0.0.1:8000/>。健康检查 <http://127.0.0.1:8000/health> 应返回 `{"status":"ok","service":"xianwen"}`。停止服务使用 `Ctrl+C`。

### 无 Key 样例与预期结果

1. 确保服务进程没有设置 `XIANWEN_MODEL_API_KEY`，开始页 Key 留空，保留默认插件，点击“开始游戏”。
2. 选择一个年度选项：应显示结算结果、实际修为变化与事件簿记录；继续下一年，十回合后进入结局。随机局的具体事件与数值可能不同。
3. 打开人物系统：在地点和年度条件满足时交谈、接委托；第四年起可交付，修为奖励只发一次。重复交付应提示拒绝。
4. 当前事件结算后打开舆图并前往另一地点：位置与版本更新，年份不变。存在待选事件时禁止移动。
5. 回首页点“继续游戏”，或刷新：应保留存档进度和已锁定事件。损坏/不兼容存档须明确提示。

同一种子下的可重复扩展对比见 [C 侧对比证据](docs/C-接入前后对比-2026-12-07.md)，命令见“测试与检查”。

### 可选真实模型

浏览器开始页可填写 Key，对局内通过设置更换。也可在启动服务前设置服务端环境变量。CLI 试玩在根目录执行：

```powershell
$env:XIANWEN_MODEL_API_KEY = "YOUR_API_KEY_HERE"
uv run python -m xianwen.ai.demo
Remove-Item Env:XIANWEN_MODEL_API_KEY
```

占位符须替换为自己的 Key。CLI 输入选项编号，`q` 退出，每次启动是新会话；无 Key 使用后备文本。当前预设及端点由 [deepseek.py](src/xianwen/ai/deepseek.py) 声明，实际服务是否提供该预设取决于提供方。真实调用可能计费，不是运行基础游戏的前提。

Key 仅保存在服务端进程内存，按 `(client_id, world_seed)` 定位，不进入存档、页面回显或日志。48,000 token 提醒，60,000 token 或 25 次调用后停止模型请求；用量未知时保守暂停本局模型调用。进程重启后 Key 会丢失，可重新填写，用量按存档恢复。

## 核心与扩展

核心掌握状态迁移、正式 ID、受限效果和回合推进；插件平台负责发现、契约校验、行动与面板；Web 提供通用渲染和请求通路。插件不得直接修改权威世界状态。

设计与公开约定：[设计说明](docs/设计说明.md)、[接口文档](docs/接口文档.md)、[契约文档](docs/契约文档.md)、[插件作者说明](docs/plugin-spec.md)、[人物 SPI](docs/plugin-person-spi.md)。最终课程报告见 [DESIGN.docx](docs/DESIGN.docx)，文字源见 [DESIGN.md](docs/DESIGN.md)，已包含指定封面、两张设计图和五人详细分工。

### 安装、启用与禁用

- 将独立扩展目录放到 `plugins/<plugin-id>/`，目录名必须与 `plugin.toml` 中 ID 相同。纯数据插件无需编译，打包时整体保留目录及声明引用的文件。
- 开始页勾选本局插件后新开游戏；默认名单来自 [plugins/plugins.toml](plugins/plugins.toml)，默认启用三份示例。不勾选任何插件仍可运行基础游戏。
- 修改默认名单只影响新局的默认勾选；已有局以存档名单为准，不提供热切换。禁用演示请取消勾选并新开一局。
- 可用 `XIANWEN_PLUGIN_ROOT` 指定插件根目录；未指定时相对工程运行目录读取 `plugins/`。修改安装目录后重启服务再开新局是推荐流程，当前不承诺热加载。
- 新增声明式插件不需要修改核心或专用页面，也无需重新构建宿主 Python 包；发行时需另外携带插件目录。若选择一体发行 ZIP，须重新打包 ZIP 才能包含新扩展。

示例：[阿岚插件](plugins/alan-example/README.md)、[舆图插件](plugins/map-example/README.md)。扩展接入核验：保持 `src/xianwen/core/` 无改动，在新局中比较入口、候选事件与实际结果；用 `git diff --exit-code -- src/xianwen/core/` 检查本次接入有无核心源码改动，另运行对比及契约测试。

插件清单非法时隔离该插件；配置整体损坏时退回基础游戏。读档时缺失/不兼容插件保留进度并隐藏入口；若已锁定其事件或可信规则改变，返回明确错误并保留原档，不静默换奖励或重抽。恢复原兼容插件完成回合或另开新局，详见契约的锁定事件兼容说明。

## 测试与检查

以下命令在工程根目录执行，与 [CI](.github/workflows/ci.yml) 一致：

```sh
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv build
```

| 覆盖范围 | 代表性测试及验证内容 |
| --- | --- |
| 正常核心与 Web | `test_default_playthrough.py`、`test_web.py`：十回合、结局、选择与恢复 |
| 边界/失败 | `test_generation_validation.py`：未知引用、禁用/越界效果；`test_deepseek.py`：模拟超时与后备 |
| 独立扩展 | `test_alan_example_plugin.py`：任务和重复领奖；`test_map_example_plugin.py`：实际地图调用 |
| 扩展接入前后 | `test_plugin_before_after.py`：相同状态和随机种子，仅插件层不同 |
| 生成地点恢复 | `test_generated_location_recovery.py`、`test_plugin_generated_location_boundary.py`：移动、续档及无事件退路 |

单独复现扩展对比：

```sh
uv run pytest tests/integration/test_plugin_before_after.py -v
```

已核验基线 `c17f18b9351f08f33ff3743266eec6378d370f57`：456 项测试通过，类型检查通过；[该提交的 CI 成功记录](https://github.com/YanYunYiZhe/XianWen/actions/runs/47783385499) 包括构建、测试、Lint、格式和类型检查。本条是历史基线，文档分支/最终发布的 CI 状态须另行核对。

### 测试发现错误的演示

在工程的**临时副本**中进行，勿在有未提交改动的工作区操作：

1. 运行 `uv run pytest tests/integration/test_alan_example_plugin.py -q`，确认通过。
2. 编辑 `plugins/alan-example/content/events.toml`，将第一处 `character_ids = ["alan-example.alan"]` 改为 `character_ids = []`。
3. 重跑同一命令：`test_every_alan_event_declares_the_character` 应失败。
4. 在编辑器中撤销这处改动并保存，再运行同一命令，应恢复通过。

这验证了“事件须声明人物才能进入 AI 可见上下文”的内容约定。本轮也在临时副本复现：故意修改后 1 failed / 16 passed，撤销后 17 passed。既有实测见 [C 岗位记录](docs/C_record.md#可现场演示的失败-恢复)。不要求额外交日志或截图。

## 协作与贡献入口

通过 [Issues](https://github.com/YanYunYiZhe/XianWen/issues) 报告复现步骤和预期/实际结果；小问题也可直接写入 PR。日常功能从 `develop` 建分支，使用 Conventional Commits（如 `fix:`、`docs:`），提交到 `develop` 的 PR；主要改动至少一名其他成员审查。

审查须有具体行为、边界、失败或接口意见；作者修复或有依据回应，更新后复核相关改动，由具备仓库权限的成员决定合并。`master` 仅接收经过 Review 和 CI 的稳定发布合并。AI 辅助意见需实际成员核对，不能替代个人审查责任。

代表性闭环：[#34](https://github.com/YanYunYiZhe/XianWen/pull/34) 锁定奖励/生成事件来源，[#37](https://github.com/YanYunYiZhe/XianWen/pull/37) 满好感交付与一次性奖励，[#51](https://github.com/YanYunYiZhe/XianWen/pull/51) 地图契约与原地刷新。意见、处理提交、复核 SHA 与剩余缺口见 [Review 闭环记录](docs/Review闭环记录.md)。

## 成员贡献与 AI 核验

身份由组长于 2026-12-07 确认；Commit/PR 是实质贡献入口，不按提交数量评分。A 的 AI 使用经过已由本人确认；B、C、D、E 的记录由组长转交各成员本人提供的内容，五人记录已收齐。以下测试数量对应各成员当时的验证版本，不代表当前全量测试数量。

| 姓名 / 学号 / 账号 | 本人实质改动及 PR | 审查他人的改动及结果 | 关键决策与 AI 核验 |
| --- | --- | --- | --- |
| 顾婷婷 / 2024302111441 / `YanYunYiZhe`（A） | [#7](https://github.com/YanYunYiZhe/XianWen/pull/7) 生成契约与核心；[#34](https://github.com/YanYunYiZhe/XianWen/pull/34) 年度插件事件；[#56](https://github.com/YanYunYiZhe/XianWen/pull/56) 生成地点恢复 | [#14](https://github.com/YanYunYiZhe/XianWen/pull/14) 核心/插件原子提交边界，批准契约文档；记录注明 Codex 辅助 | 采用 AI 事件提案方案，亲自核对合法提案、未知地点及越界奖励测试，确认核心控制登记；本人于 2026-12-07 确认，详见下文 |
| 田梦婷 / 2024302111144 / `ToMaTo0304`（B） | [#23](https://github.com/YanYunYiZhe/XianWen/pull/23) 人物行动提交；[#46](https://github.com/YanYunYiZhe/XianWen/pull/46) 地图平台 | [#34](https://github.com/YanYunYiZhe/XianWen/pull/34)、[#51](https://github.com/YanYunYiZhe/XianWen/pull/51) 提出具体问题，修复后批准 | 在 [PR #50](https://github.com/YanYunYiZhe/XianWen/pull/50) 中，采用 AI 提出的地图移动诊断建议并修改代码：核心移动函数失败时，服务端记录函数名和异常，同时保留原用户提示。用签名不匹配的函数测试，确认日志能定位到 `move_player`，玩家仍收到 `move_failed`，角色位置不变。 |
| 田代文利 / 2024302111238 / `tian15919`（C） | [#37](https://github.com/YanYunYiZhe/XianWen/pull/37) 人物任务链；[#45](https://github.com/YanYunYiZhe/XianWen/pull/45) 地图插件；[#62](https://github.com/YanYunYiZhe/XianWen/pull/62) 接入对比测试 | [#14](https://github.com/YanYunYiZhe/XianWen/pull/14) 使用者视角明确版本/存档；[#51](https://github.com/YanYunYiZhe/XianWen/pull/51) 浏览器复核并提补充意见 | 拒绝 AI 将终局人物收束设在第 10 年的方案：该年固定灵潮调度，普通候选池不参与，改为第 9 年。改回第 10 年复跑时 3 条用例失败，还原后 17 passed；该结果由 C 本人提供，机制背景见 [C 岗位记录](docs/C_record.md)。 |
| 赵浚乔 / 2024302111033 / `zhangbanbanzbb`（D） | [#15](https://github.com/YanYunYiZhe/XianWen/pull/15) 新核心 Web；[#25](https://github.com/YanYunYiZhe/XianWen/pull/25) 人物行动；[#51](https://github.com/YanYunYiZhe/XianWen/pull/51) 地图页面 | [#27](https://github.com/YanYunYiZhe/XianWen/pull/27) 指出预算测试可空转；[#37](https://github.com/YanYunYiZhe/XianWen/pull/37) 指出满好感交付问题，后由 B 复核修复 | 拒绝 AI 初版让地图面板读取固定字段 `locations` 的方案，改为按插件声明的键读取；使用自定义键用例验证，更换键名后仍能显示地点并完成移动。 |
| 朱开滢 / 2024302111438 / `iirenezhu`（E） | [#12](https://github.com/YanYunYiZhe/XianWen/pull/12) 模型叙事与预算；[#27](https://github.com/YanYunYiZhe/XianWen/pull/27) 内容生成；[#54](https://github.com/YanYunYiZhe/XianWen/pull/54) 联调报告 | [#48](https://github.com/YanYunYiZhe/XianWen/pull/48) 要求补旧档升级回归；A 已补，D/C 复核 | 在 [PR #27](https://github.com/YanYunYiZhe/XianWen/pull/27) 中，D 指出旧测试在模型会话丢失时也可能通过。采用 Codex 建议新增低用量用例：首回合仅消耗 1,000 Token，下一回合应再次请求模型；同时保留预算耗尽后备用例。用模拟 HTTP 响应核对请求次数与页面叙事，确认有余额会发第二次请求，达到 60,000 Token 时不再请求且游戏继续。E 提供的当时验证结果：本地 286 项测试与 GitHub CI 通过。 |

C 另提供来源文件名 `C-Review闭环.md`；该文件尚未包含在当前文档分支，因此暂不添加不可访问的文件链接，以上核验内容已完整录入。

**A 的 AI 事件提案核验（顾婷婷于 2026-12-07 本人确认）：**AI 建议事件内容只作为提案，核心负责校验、分配正式 ID 和登记；本人采用该方案，并亲自核对合法提案、未知地点及越界奖励的测试，确认合法提案通过后才登记，非法引用和越界效果被拒绝。实现见 [生成校验](src/xianwen/core/generation/validation.py) 与 [登记](src/xianwen/core/generation/commit.py)；复现命令为 `uv run pytest tests/unit/test_generation_validation.py tests/unit/test_generation_commit.py -q`。本人使用与验证经过由本人确认，技术结论另有仓库测试可复现。

## 许可与已知限制

本项目采用 [MIT License](LICENSE)，版权使用五位成员的 GitHub 用户名署名。选择理由是允许他人学习、修改、复用与分发，并要求保留版权和许可声明。MIT 不改变第三方组件自己的许可；关键依赖的许可及分发注意事项见 [第三方许可说明](docs/第三方许可说明.md)。

- 当前用途是本机单人运行；`client_id` 只定位模型会话，不构成身份认证，多人共享部署需要额外会话隔离。
- 浏览器存档和用量不是防作弊边界；清除浏览器数据会丢失本地存档，重要进度请自行备份。
- 生成内容与生成地点恢复保留现有功能和固定合法提案测试；本轮不附额外定向地点补测材料，也不要求正常试玩每局生成地点。
- 真实第二评审模型与 Web 自动伏笔评分已取消；保留评分接口/Mock 仅用于核心测试。
- 阿岚人物收束事件不修改核心结局 ID；事件年份/地点门槛与已实现 SPI 的限制见插件文档。
- 插件升级若改变锁定事件规则，旧局可能需要恢复原插件才能继续；当前没有自动迁移所有旧 schema 的承诺。
- 现有 ZIP/Tag 是旧候选，不能代表本轮文档修订。个人 AI 记录补齐、文档集成后由 E 冻结最终提交并核对 CI、制品和运行结果，发布决定写并列 release/RELEASE.md。

发布时在工程并列的 `release/RELEASE.md` 记录最终 Commit、Tag 目标、制品 SHA-256、运行命令和实际结果；届时该文件是发行物运行入口。尚未发布时不提供虚构的发行下载链接。

## 课程候选打包与运行自检

示例中的 `v0.1.0-course.2` 必须先由 E 在最终提交上创建；若采用其他版本，替换为实际 Tag，并使用新的输出目录。脚本按 Tag 生成文件名，从 pyproject.toml 读取项目版本；遇到已有 ZIP 或摘要文件会拒绝覆盖。旧 course.1 仅为历史候选。

独立扩展包的安装、使用与兼容说明见 [扩展交付与使用](docs/扩展交付与使用.md)。在完整工程根目录、工作区干净且本地 Tag 指向 HEAD 时运行：

```sh
uv run python scripts/build_course_packages.py --output ../release-course.2 --tag v0.1.0-course.2
```

运行发行 ZIP 解压后，进入其中的 xianwen 目录，执行 `uv sync --frozen --python 3.12`，再执行 `uv run python scripts/check_course_delivery.py`。该脚本通过真实本机 HTTP 验证十回合、续档、任务/地图与故障隔离，不调用真实模型。正式发布决定仍由团队在 RELEASE.md 中说明；不将本地 Tag 当作远程 CI 或人工 Review 的证明。

## 文档与目录

从 [交付文档索引](docs/交付文档索引.md) 阅读；该索引区分正式说明、参考契约与历史工作记录，并给出交给 E 的打包清单。

`src/xianwen/core/` 为规则与状态，`plugins/` 为独立扩展，`src/xianwen/plugins/` 为平台，`web/`、`templates/`、`static/` 为网页，`ai/` 为模型适配，`tests/` 为单元及集成测试。`legacy/` 仅保留兼容实现与测试，Web 已使用新版 `GameState`。

- [产品与验收范围](docs/prd-v1.md)
- [系统设计说明](docs/设计说明.md) / [技术方案](docs/tech-design-v1.md)
- [五人分工](docs/分工说明.md) / [Review 闭环记录](docs/Review闭环记录.md)
- [阶段四联调报告](docs/阶段四联调测试报告-2026-12-07.md) / [当前进度](PROGRESS.md)
