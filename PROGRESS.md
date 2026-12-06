## 当前状态
- 集成基线 `origin/develop` `084a519`（#33/#34/#35/#36/#37/#39/#42/#43/#47/#48/#49 已合），地图契约 #46 本次并入。
- 地图插件可以只有 `plugin.toml` + `ui.json`：没有 `events.toml`、没有 `people.json` 也能加载并进导航（`list_plugin_entries`）。
- 地图面板只读核心 `get_map_view`；移动只走 `plugins/map_host.py::core_move_player`，按 `move_player(state, target_location_id, *, expected_version)` 调用并取 `MapMoveResult.state`，平台只做前置复核与结果契约校验。
- 地图核心调用发生类型错误时写宿主诊断日志，响应继续使用 `move_failed`。
- 阿岚旧版 `herb_talk` 锁定存档的指纹升级回归已补（#48）：升级后 409 保留原状态，恢复旧插件结算后再升级可继续。
- 人物登记、行动原子留痕、候选摘要优先级与诊断异常隔离保持不变。
- 本地全量 pytest、Ruff、mypy 退出码均为 0；样例 `examples/map-example/` 可直接复制进 `plugins/`。

## 下一步
- C 的 #45 按 `examples/map-example` 调整声明；D 按接口文档 3.27 复用 `/game/plugins/actions`，按面板数据源分派。
- D 接入地图页面后，把顶栏入口从 `list_plugin_ui` 换成 `list_plugin_entries`。
- PR31 回归测试同步最终基线后集成。

## 已知问题
- 地图面板暂无 HTML 模板与路由，属 D 的页面范围；平台只提供投影与移动请求形状。
- 旧档锁定旧版阿岚事件时升级将安全拒绝，须恢复原插件完成回合；无法恢复则保留旧档另开新局。
- 未进行真实模型调用；pytest 存在第三方 Starlette/httpx 弃用警告。
