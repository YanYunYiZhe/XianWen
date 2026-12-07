# XianWen

浏览器端修仙文字游戏（课程 MVP）。规则由确定性 Python 代码执行，AI 只负责允许范围内的剧情扩写。

## 环境要求

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

## 安装

```powershell
uv sync
```

若本机尚无 Python 3.12，可先执行：

```powershell
uv python install 3.12
uv sync
```

## 启动

```powershell
uv run uvicorn xianwen.main:app --reload
```

健康检查：访问 `http://127.0.0.1:8000/health`，应返回 `{"status":"ok","service":"xianwen"}`。

### 命令行试玩真实叙事

在当前 PowerShell 会话设置 DeepSeek Key，将占位符换成自己的 Key。

```powershell
$env:XIANWEN_MODEL_API_KEY = "YOUR_API_KEY_HERE"
uv run python -m xianwen.ai.demo
Remove-Item Env:XIANWEN_MODEL_API_KEY
```

命令会显示每回合的叙事来源并等待选择编号，输入 `q` 退出。没有 Key 时使用后备文本。每次启动是一个新会话，模型用量达到 48,000 token 会提示，达到 60,000 token 或 25 次调用后停止发起请求。命令行与浏览器都使用新版 `GameState` 回合管线。

浏览器里也可以在开始页填写可选的模型 Key，或在对局中通过「设置」更换；Key 只保存在服务端内存，按浏览器 `client_id` 与本局世界种子归属，不写入存档、不回显、不写日志。

## 质量命令

本地与 CI 使用同一组命令：

```powershell
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv build
```

## 项目结构

```text
src/xianwen/core/state/       玩家与世界状态、世界迁移
src/xianwen/core/events/      种子、叙事、地图查询与移动
src/xianwen/core/generation/  内容提案、校验与登记
src/xianwen/core/legacy/      旧固定事件兼容与迁移测试
src/xianwen/plugins/          插件加载、人物面板、地图面板与行动
src/xianwen/web/              页面路由、存档、插件与模型会话
src/xianwen/static/           原生 JS 与样式
src/xianwen/templates/        Jinja2 页面
plugins/                      人物与地图示例插件
examples/map-example/         地图插件最小样例
tests/                        单元与集成测试
.github/workflows/ci.yml
docs/                         产品、接口、契约与设计文档
```

Web 已使用新版 `GameState`；`legacy/` 只保留兼容测试，不再是页面主流程。

## 安全提示

- 不要提交 `.env`、API Key 或真实模型凭据。
- 用户 Key 只保存在服务端进程内存，按 `(client_id, world_seed)` 定位会话；不写入存档、不回显、不写访问日志或 APM。
- 模型用量以存档 `usage` 为基线，进程内计数取较大值；预算不是防作弊边界。
- `client_id` 只用于定位会话槽，不能证明会话归属；多人共享部署需额外加服务端会话校验。

## 当前功能

- 10 回合文字修仙流程，刷新后从 `localStorage` 恢复同一回合。
- 人物插件通用面板：交谈、任务、交付与私有进度，新增插件无需改页面。
- 地图插件通用页面：查看已登记地点、受控前往；移动不推进年份或回合。
- 模型 Key 可选：开始页填写或对局内更换；无 Key 时使用后备文本。
- 设置弹窗显示会话状态、Key 来源、调用次数、token 用量与预算提示。

## 团队分工

| 角色 | 负责范围 |
| --- | --- |
| A | 核心规则、世界状态与回合结算 |
| B | 插件平台、公开契约与地图平台 |
| C | 独立扩展（阿岚人物插件、地图示例插件） |
| D | Web 页面、插件面板、地图页面与本地存档 |
| E | AI 接入、模型会话、测试与发布 |

成员姓名、审查闭环与个人说明见 `docs/分工说明.md` 与各人的岗位记录。

## D 的个人贡献

- Web 最小闭环、新版 `GameState` 接管、本地续局、事件簿与顶栏导航。
- 通用人物面板、人物行动 JSON 通路、本局插件名单与存档兼容。
- 模型用量查询与 Key 注入：`(client_id, world_seed)` 会话、设置弹窗、预算前置判断。
- 地图 Web 接线：`list_plugin_entries`、按 `plugin.kind` 分派面板、`execute_map_move`、原地刷新与错误映射。
- Web/存档相关测试与文档同步；详细阶段见 `docs/D_record.md`。

## AI 使用核验

- AI 用于辅助生成代码、测试与文档草稿；所有改动经本地 Ruff、mypy、pytest 与 CI 验证。
- 模型叙事由 E 的客户端与核心契约约束；AI 不直接提交状态、不分配正式 ID、不改存档契约。
- 仓库不包含 `.env`、API Key 或真实模型凭据；测试使用 MockTransport，不发起外部请求。

## 文档

- 产品范围：`docs/prd-v1.md`
- 技术方案：`docs/tech-design-v1.md`
- 分工说明：`docs/分工说明.md`
- 第一阶段任务：`docs/第一阶段任务书.md`
- 当前进度：`PROGRESS.md`
