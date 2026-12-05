## 当前状态
- 已从最新 origin/develop `9f0e999` 创建本地功能分支 `codex/relation-event-candidates`，工作树 `.worktrees/relation-event-candidates`。
- 已接入 PR28 `9592d81`；代码和接口/契约/设计文档自动合并，仅 PROGRESS.md 冲突，已按当前状态整理。
- 合并后 298 项测试、mypy 58 文件、Ruff lint 与格式检查全部通过。
- 核心 prepare_turn 和 submit_choice 已有 seeds 参数；collect_seed_pool 在传入 seeds 时替换基础池，再追加存档里的生成事件。
- 本次只准备开发分支，尚未实现关系事件年度接线；未推送或合并远程 PR。

## 下一步
- 宿主按本局名单与版本兼容规则组装可信种子：BASE_SEEDS + collect_plugin_seeds(registry, state)，不要重复追加生成事件。
- D 在 prepare_web_turn 的无模型/有模型路径以及 start/next/resume 调用处传入一致种子池。
- 玩家年度选择提交时也传入同规则的可信种子，确保已锁定插件事件能找到效果定义；保留现有 pending，不重抽。
- A 补条件未满足、门槛满足、结算去重、奖励不覆盖 pending、刷新恢复及无插件回退的集成测试。
- 按实际改动同步接口、契约、设计文档，等待 PR28 远程集成后再同步 develop 复测。

## 已知问题
- 当前默认 Web prepare/submit 尚未传入插件种子，关系事件不能通过完整浏览器年度链路出现并结算。
- 锁定插件事件遇插件缺失或版本不兼容的恢复策略尚待与 B/D 明确，不能悄悄改抽或使用未校验效果。
- pytest 有第三方 TestClient 弃用警告；原工作区内容保持不变。
