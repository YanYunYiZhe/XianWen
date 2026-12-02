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

命令会显示每回合的叙事来源并等待选择编号，输入 `q` 退出。没有 Key 时使用后备文本。每次启动是一个新会话，模型用量达到 48,000 token 会提示，达到 60,000 token 或 25 次调用后停止发起请求。这个入口走新版核心，浏览器仍使用旧回合。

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
src/xianwen/core/events/      种子、叙事与新回合结算
src/xianwen/core/generation/  内容提案、校验与登记
src/xianwen/core/legacy/      当前 Web 使用的固定事件兼容流程
src/xianwen/web/              页面路由与第一版存档
tests/                        测试
.github/workflows/ci.yml
docs/                         产品、接口、契约与设计文档
```

当前网页仍使用 `legacy/`；新 `GameState` 核心流程尚未接入 Web。

## 安全提示

- 不要提交 `.env`、API Key 或真实模型凭据。
- 用户 Key 只应存在于页面内存，经服务端即时转发，不写入存档或日志。

## 文档

- 产品范围：`docs/prd-v1.md`
- 技术方案：`docs/tech-design-v1.md`
- 分工说明：`docs/分工说明.md`
- 第一阶段任务：`docs/第一阶段任务书.md`
- 当前进度：`PROGRESS.md`
