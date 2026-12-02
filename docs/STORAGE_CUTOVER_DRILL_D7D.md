# D7d — 存储切换演练报告模板

> 当前仓库中的自动报告仅记录 CI 演练结果。生产演练须在单独授权后执行，不能将 CI 报告改写为生产成功证明。

## 演练元数据

- Run ID：
- Commit SHA：
- Environment：CI / staging / production
- 开始时间（UTC）：
- 结束时间（UTC）：
- 执行人 / 复核人：
- 变更单 ID：

## 检查结果

| 检查项 | 状态（passed/failed/skipped） | 证据 | 备注 |
|---|---|---|---|
| 后端测试 | | | |
| PostgreSQL 16 集成 | | | |
| Fake R2 / readiness | | | |
| 前端测试与构建 | | | |
| 生产只读冒烟 | | | 仅经批准后执行 |
| 文件抽样 SHA-256 | | | 仅经批准后执行 |
| 业务验收 | | | 仅经批准后执行 |

## 故障注入与恢复演练

| 场景 | 预期行为 | 实际结果 | 证据 |
|---|---|---|---|
| PostgreSQL 不可用 | `/ready` 非成功；不误报就绪 | | |
| R2 不可用 | `/ready` 非成功；不暴露 provider 凭证/原始异常 | | |
| 对象校验失败 | 对账报告 blocker；不自动删除/覆盖源文件 | | |
| 部分迁移失败 | 保留 Manifest 失败状态，可定位并续跑 | | |
| 恢复目标不隔离/非空 | 恢复工具拒绝执行 | | |

## 汇总

- Passed：
- Failed：
- Skipped：
- Blockers：
- Overall status：
- Go / No-Go：
- 后续行动与负责人：

## 明确限制

CI 演练使用临时 PostgreSQL 与 fake/local object storage。它只能证明测试覆盖的代码路径在测试环境工作，不证明真实 Neon/R2 权限、网络、配额、数据迁移、生产恢复或 RPO/RTO。
