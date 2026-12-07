# A4 — Free Demo 存储状态与恢复提示

## 状态

A4 由 PR #51（后端只读状态检测）和 PR #52（前端状态展示）组成。两部分均合并后才标记 A4 完成。

## 状态接口

`GET /demo/status` 使用现有 Session 认证，只返回当前 Session 的状态：

- `checks.database`：SQLite 数据库可用性
- `checks.object_storage`：本地对象存储可用性
- `checks.demo_corpus`：六份仓库演示样例的初始化/缺失状态
- `checks.embedding`：当前 Session 文档的向量索引状态
- `demo_corpus`：期望样例数量、已初始化数量和缺失源对象数量
- `documents`：文档数以及 indexed/pending/indexing/failed 计数
- `recovery_guidance`：样例、用户上传文件、会话数据和 Embedding 的恢复边界

## 运行与成本边界

- 状态接口只读，不创建数据库/目录，不触发自动恢复，不全量扫描文件系统。
- 不调用 Embedding、LLM、Reranker 或其他外部 Provider。
- 前端刷新状态不会触发重新索引；样例初始化仍须用户显式点击现有按钮。
- Embedding 待处理/失败时，界面明确提示重新索引可能调用付费 Provider，不自动执行。
- Render Free 本地文件系统是临时存储，重启、重新部署或实例替换后数据可能丢失。

## 数据恢复边界

- 六份版本控制的演示样例可在当前有效 Session 下显式初始化/恢复。
- 原始用户上传文件若本地源对象丢失，无法从仓库恢复。
- SQLite 与 Session 同时丢失时，旧会话、聊天历史和 Trace 无法由样例初始化流程恢复；需要新建 Session。
- 本功能不是备份或灾备系统，不承诺自动恢复、RPO 或 RTO。
