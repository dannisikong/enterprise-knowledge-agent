# Enterprise Knowledge Agent — Project Roadmap

> 本文档是项目待办与阶段状态的唯一事实来源。最后更新：2026-12-08  
> 状态只反映已核实的代码/交付进度；代码合并不等于线上部署或验收。

## 状态定义

- **待开始**：尚未开始。
- **进行中**：正在开发或处理。
- **待验收**：代码已完成/合并，但仍需测试、配置或线上验证。
- **已完成**：达到该事项定义的验收标准。
- **暂缓**：有意延后，不代表遗忘。

## 当前优先级与路线图

| 优先级 | 阶段/事项 | 状态 | 说明 |
|---|---|---|---|
| P0 | C：管理员监控后台前端（C1–C5） | 已完成（代码已合并；尚未部署） | 独立 `/admin` 入口、Dashboard、Trace 列表/详情、H5 适配与自动化测试均已合并 |
| P0 | D：免费 Demo 存储架构调整 | 已完成（A1–A5、A6a、A6b、A6c 均已合并；未部署） | 不依赖 Cloudflare R2/Neon；默认采用 Render Free 本地 SQLite + LocalObjectStorage，接受临时存储；不创建付费资源 |
| P0 | E：PR #15–#55 线上部署与验收 | 待验收 | PR #15–#55 代码均已合并；线上部署/环境变量变更仍需用户单独明确授权 |
| P1 | B2 Vector / Hybrid 检索评估 | 已完成（离线基准结果已归档） | Keyword、Vector、Hybrid 三种模式的 Recall、Evidence Recall、Evidence Complete 和 MRR 已完成对比 |
| P1 | 答案质量评估 | 进行中（2.2.1–2.2.4 已完成；2.2.5 待真实 Trace） | 标注集、评分规范、离线评估器和自动化验证已合并；尚无真实回答可供人工评分 |
| P1 | 基于 Trace/反馈的 RAG 质量优化 | 待开始 | 优先分析 multi-document、complex 和 no-answer 场景 |
| P2 | 剩余故障容错场景 | 待开始 | 数据库/磁盘、并发会话、索引、流式中断、资源限制等 |
| P2 | 工程文档与求职作品集收尾 | 已完成（A6c 文档已合并；线上部署/真实数据验收仍单独待授权） | README、架构、安全与故障说明、5–8 分钟演示脚本、作品集验收清单已归档 |
| 持续 | 项目档案维护 | 持续 | 在 `docs/` 中记录重要决策、每日进展、PR、测试和部署验收 |

## 阶段 C：管理员监控后台

**目标**：让管理员能够查看系统运行情况、定位单次问答问题，并查看用户反馈。与普通聊天入口分离，但复用当前仓库、前端应用、后端和数据层；不新增 Render 服务。

| 子阶段 | 内容 | 状态 | 验收要点 |
|---|---|---|---|
| C1 | 管理员登录与后台基础框架 | 已完成（PR #22 已合并；尚未部署） | 安全恢复登录态；HttpOnly Cookie；CSRF 方案经代码核实；权限隔离 |
| C2 | Dashboard | 已完成（PR #23 已合并；尚未部署） | 请求量、成功/错误/无答案率、耗时、趋势、反馈分布 |
| C3 | Trace 列表 | 已完成（PR #24 已合并；尚未部署） | 分页、筛选、搜索、状态与时间过滤 |
| C4 | Trace 诊断详情 | 已完成（PR #25 已合并；尚未部署） | 检索证据、模型事件、重试/备用模型、失败阶段、反馈 |
| C5 | H5 适配与自动化测试 | 已完成（PR #26 已合并；尚未部署） | 移动端导航与布局；新增 Vitest/jsdom 组件测试并纳入 CI |

入口约定：
- `/`：普通知识库聊天。
- `/admin`：管理员登录与监控后台。

已存在的后端 API（开发时仍需以当前代码为准）：
- `POST /admin/auth/login`
- `GET /admin/auth/me`
- `POST /admin/auth/logout`
- `GET /admin/observability/dashboard`
- `GET /admin/observability/traces`
- `GET /admin/observability/traces/{trace_id}`
- `GET /admin/observability/audit-logs`

安全注意：
- `ADMIN_PASSWORD` 由项目所有者在部署平台自行设置，至少 16 字符，不通过聊天传递。
- `ADMIN_COOKIE_SECURE=true`。
- 不在 LocalStorage 保存管理员 Cookie、密码或 CSRF 凭证。
- C1 开发前必须检查现有认证路由、CORS、Cookie 和 CSRF 实现，不能假设刷新后内存中的 CSRF Token 仍存在。
- 管理后台不得暴露 Provider API Key、密码、原始内部堆栈或其他秘密。

## 阶段 D：持久化与备份

**目标（2026-12-06 修订）**：面向零新增存储费用的求职 Demo，默认使用 SQLite + LocalObjectStorage，并明确接受 Render Free 临时文件系统的数据丢失风险；不再要求 Neon 或 Cloudflare R2。此前 PostgreSQL、R2、迁移和云备份代码保留为可选扩展能力，不作为 Demo 运行前提。

**当前已确认方案（2026-12-06）**：
- 默认 Demo：`APP_ENV=demo`、SQLite（不设置 `DATABASE_URL`）和 `STORAGE_BACKEND=local`。
- 不使用或要求 Cloudflare R2、Neon PostgreSQL、Bucket/API Token 或独立云备份服务；不创建付费资源。
- Render Free 本地文件系统为临时存储，SQLite、上传源文件、Trace、会话等可能在重启/重新部署/实例替换后丢失。此方案是可接受数据易失的作品集 Demo，不是持久化生产架构。
- 本地加密备份仅为用户手动操作，不是自动异地备份或灾备。
- 模型、Embedding、Reranker 等第三方 API 仍可能产生调用费用，不能将存储免费等同于整个应用运行免费。

**历史方案（已被 2026-12-06 决策取代，不作为当前 Demo 部署目标）**：
- Neon PostgreSQL Free 作为结构化数据主库；Cloudflare R2 Standard 免费额度内保存原始文件。
- 不创建付费独立备份云服务（例如 B2）；使用项目已有加密备份能力生成本地备份，由用户手动下载并保存在个人设备/离线介质。
- 免费额度是硬约束：不升级付费套餐、不启用按量付费扩容、不创建付费资源；接近额度上限时暂停新增上传/写入或回退到本地演示，不自动产生费用。
- 此方案是求职 Demo 的成本/可用性折中，不等同于生产级异地灾备；Neon/R2 免费额度、保留期限、超额处理和服务商政策需在实际创建时再次核验。
- 第一阶段继续以 JSON 序列化保存向量，暂不引入 pgvector；Embedding 继续使用 DashScope text-embedding-v1。
- 保留本地 SQLite 和本地文件存储实现，供本地开发与自动化测试使用；继续使用现有 Render 前后端服务，不新增部署服务。
- 云资源创建、付费服务、环境变量设置、数据迁移和部署均须另行取得用户明确授权。

**PR 计划与状态**：

| 子阶段 | 分支 | 内容 | 状态 |
|---|---|---|---|
| D1 | `feat/storage-abstraction-d1` | 统一 SQLite 连接入口；定义 ObjectStorage Protocol 和 LocalObjectStorage；文档处理改为基于 bytes | 已完成（PR #27 已合并；尚未部署） |
| D2a | `feat/postgres-adapter-d2` | SQLAlchemy 2.x、psycopg 3、连接池、PostgreSQL 引擎配置与连接层测试 | 已完成（PR #28 已合并） |
| D2b | `feat/postgres-business-compat-d2` | 核心业务服务跨数据库适配、SQLite/PostgreSQL SQL 兼容、PostgreSQL 16 CI 集成测试 | 已完成（PR #29 已合并；尚未连接 Neon 或迁移生产数据） |
| D3 | `feat/postgres-migrations-d3` | Alembic schema migration、SQLite 导出/导入、数据完整性校验 | 已完成（PR #30 已合并；尚未迁移生产数据） |
| D4 | `feat/r2-object-storage-d4` | R2 S3-compatible 实现、对象权限隔离、失败补偿与文件迁移支持 | 已完成（PR #31 已合并；尚未创建 R2 Bucket、连接真实 R2 或迁移线上文件） |
| D5a | `feat/migration-manifest-d5` | 版本化迁移 Manifest、原子持久化、数据库阶段状态、对象迁移记录与流式 SHA-256 | 已完成（PR #32 已合并；仅基础框架） |
| D5b | `feat/r2-file-migration-d5b` | 本地文件到 R2 迁移、SHA-256 校验、幂等上传与断点续传 | 已完成（PR #33 已合并；未连接真实 R2、未迁移生产文件） |
| D5c | `feat/storage-reconciliation-d5c` | 数据库/对象对账、孤儿对象与缺失文件报告、失败恢复与完整迁移验收 | 已完成（PR #34 已合并；尚未连接真实 R2/Neon） |
| D6a | `feat/backup-manifest-d6a` | 版本化 Backup Manifest、备份任务状态、数据库/对象组件、artifact 元数据、SHA-256、加密元数据与保留策略 | 已完成（PR #35 已合并；仅元数据框架） |
| D6b | `feat/postgres-backup-d6b` | PostgreSQL 备份执行器、pg_dump、加密、校验、失败处理与备份存储接口 | 已完成（PR #36 已合并；仅 CI PostgreSQL 16 验证，未连接 Neon/生产备份） |
| D6c | `feat/r2-backup-d6c` | R2 对象增量备份、跨供应商目标适配、加密索引、SHA-256 校验与失败续跑 | 已完成（PR #37 已合并；仅模拟/CI 验证，未连接真实 R2/B2） |
| D6d | `feat/restore-drill-d6d` | 数据库/对象恢复、完整性核对、隔离环境恢复演练与恢复手册 | 已完成（PR #38 已合并；仅 CI/本地隔离环境验证，未执行生产恢复） |
| D7a | `feat/storage-cutover-preflight-d7a` | 生产配置 fail-closed 校验、`/ready` 数据库与对象存储依赖检查、自动化测试 | 已完成（PR #39 已合并；尚未连接真实 Neon/R2 或部署） |
| D7b | `feat/storage-migration-preflight-d7b` | 生产迁移预检、数据清单和迁移报告 | 已完成（PR #40 已合并；未执行生产预检） |
| D7c | `feat/storage-cutover-runbook-d7c` | 生产切换步骤、回滚方案和故障手册 | 已完成（PR #41 已合并；仅文档，未执行生产切换） |
| D7d | `feat/storage-cutover-acceptance-d7d` | 线上验收清单、自动化冒烟测试和演练报告 | 已完成（PR #42 已合并；未执行生产验收） |
| D8a | `feat/production-resource-readiness-d8a` | 原始生产级 Neon/R2/独立备份资源设置规范与只读预检 | 已完成（PR #43 已合并；当前免费 Demo 方案由 D8b 覆盖） |
| D8b-1 | `feat/free-tier-resource-plan-d8b` | Neon Free + R2 免费额度资源指南、费用边界、手动本地加密备份与预检说明 | 已完成（PR #44 已合并；仅文档，不创建资源） |
| D8b-2 | — | Neon/R2 资源接入 | 暂缓（当前 Demo 不依赖这些资源；不创建/配置） |

**备份与恢复目标（免费 Demo 配置）**：
- 不承诺生产级 RPO/RTO；此前 RPO 24 小时、RTO 4 小时仅为生产级设计目标，未在真实服务上验证，不适用于当前免费 Demo 方案。
- A5a 已提供 SQLite + LocalObjectStorage 的本地手动加密备份/隔离恢复 CLI；A5b 已提供管理员认证保护的手动备份下载。
- 备份密钥由用户独立保管；不要与备份文件放在同一位置。丢失密钥将无法恢复。
- 不配置付费独立云备份目标，不承诺自动异地备份；恢复只能先到全新隔离目录，在线覆盖恢复不在当前范围。

**当前 D1–D7d 边界**：
- 已有统一 SQLite 连接工厂，现有 sqlite3 行为保持兼容。
- 已有 ObjectStorage Protocol（put/get/delete/list）和 LocalObjectStorage，文档上传、解析、删除及过期会话清理已走存储抽象。
- D2 已引入 SQLAlchemy 2.x、psycopg 3、DATABASE_URL 解析、PostgreSQL 连接池与 pre-ping；保留本地 SQLite/sqlite3 服务行为。
- PR #29 已将 Document、Session、Conversation、Observability、Admin Auth 等核心服务接入统一兼容连接边界，并处理消息 `rowid`、`PRAGMA table_info`、`INSERT OR REPLACE`、标量 `MAX()`、`AUTOINCREMENT` 等 SQLite 专属 SQL 差异。
- GitHub Actions 已启动 PostgreSQL 16 服务执行真实集成测试，覆盖核心 schema 初始化、Session、对话历史/摘要、Trace/反馈/Dashboard 与管理员认证；PR #29 最新 CI：SQLite 后端 127 passed / 1 skipped，PostgreSQL 集成 1 passed，前端检查/构建通过。
- D2 核心服务的 PostgreSQL 兼容已通过 CI 验证；D3 已加入 Alembic 初始 schema adoption revision，以及 SQLite JSONL 导出包和事务式 SQLite/PostgreSQL 导入、SHA-256 与逐表行数/内容摘要校验。PR #30 CI：SQLite 后端 130 passed / 2 skipped，PostgreSQL 16 集成 2 passed，前端测试/构建通过。
- D3 迁移工具已在 CI 的 SQLite 与 PostgreSQL 16 环境验证，但尚未连接 Neon 实例，也未迁移生产历史数据或验证生产环境；导出包不包含上传的原始文件，原始文件迁移由 D5 处理。
- D4（PR #31）新增基于 boto3 的 Cloudflare R2 S3-compatible 适配器，保留 LocalObjectStorage 默认实现；R2 仅在显式配置 `STORAGE_BACKEND=r2` 时启用。支持私有 Bucket 使用方式、安全随机文档 Key、HTTPS endpoint 校验、上传/下载/删除/exists/分页 list、provider 错误脱敏、上传失败补偿和对象存储故障下的清理容错。
- D4 CI：后端 152 passed / 2 skipped，PostgreSQL 16 集成 2 passed，前端测试/typecheck/build 全部通过。测试使用 fake S3 client，不访问真实 Cloudflare 服务。
- D4 未创建 Bucket/API Token、未迁移现有对象、未修改 Render 环境变量、未部署；对象孤儿清单/核对和批量迁移仍留待 D5。
- D5a（PR #32）新增版本化 JSON MigrationManifest，支持原子写入、状态恢复、数据库导出/导入验证记录、对象迁移明细和错误记录；新增流式 SHA-256 文件计算。Manifest 不保存连接凭证或签名 URL。
- PR #32 已合并，merge commit `4d871eda609eae5c45dfc6da24573c0d5b75ac98`。该 PR 只完成 D5 的基础记录框架，尚未实现 R2 文件批量传输、完整迁移编排、断点续传执行器或迁移后对账；D5 整体仍进行中。
- PR #32 未创建 Neon/R2 资源、未迁移生产数据、未修改 Render 环境变量、未部署。
- D1/D2 均未创建 Neon/R2 资源、迁移生产数据、修改 Render 配置或部署。

- D5c（PR #34）新增只读对账服务与 CLI，比较数据库文档元数据、对象存储清单/内容及可选迁移 Manifest；识别 missing_object、orphan_object、size_mismatch、checksum_mismatch、manifest_missing、manifest_unverified、verification_error，并生成 JSON/Markdown 报告。对象列表失败时不推断孤儿对象；报告 complete=false 时不得视为对账通过。该工具不修改数据库、对象或 Manifest，不自动修复/删除。
- PR #34 merge commit：`37540b657ce901f173ce875f790a47ee890e416c`。修复提交 `4241af4724e958107855bce0f4d5e74aac12a331` 对应 GitHub Actions run #173（ID `46793076447`）：Backend tests、PostgreSQL Alembic/integration tests、Frontend tests、typecheck/build 全部 success。
- D1–D5c 均已完成代码合并与 CI 验证，但尚未连接真实 Neon/R2、未创建生产资源、未迁移生产数据、未修改 Render 环境变量、未部署。

**待办**：
- [x] 确定 Neon PostgreSQL + Cloudflare R2 方案及备份/恢复设计方向。
- [x] 建立数据库连接与对象存储抽象（D1）。
- [x] 建立 SQLAlchemy/psycopg PostgreSQL 引擎适配与连接层测试（D2 PR #28）。
- [x] 完成核心业务 SQL 跨数据库兼容及 PostgreSQL 16 CI 集成验证（D2 PR #29）。
- [ ] 在 D3/D7 之后按授权连接 Neon，执行迁移演练和生产环境验证。
- [x] 建立 Alembic schema migration 与 SQLite 数据导出/导入及完整性校验工具（D3 PR #30；尚未迁移生产数据）。
- [x] 完成 R2 对象存储适配（D4 PR #31；仅代码和 fake-client CI 验证，未连接真实 R2）。
- [x] 建立迁移 Manifest 与流式 SHA-256 基础能力（D5a PR #32；不代表 D5 整体完成）。
- [x] 完成本地文件到 R2 迁移执行器及 SHA-256 校验（D5b PR #33；尚未迁移生产文件）。
- [x] 完成数据库与对象存储只读对账及 JSON/Markdown 报告（D5c PR #34；尚未连接真实 R2/Neon）。
- [x] 建立版本化 Backup Manifest 与备份任务元数据框架（D6a PR #35；不代表已执行真实备份）。
- [x] 完成 PostgreSQL 备份执行器（D6b PR #36；仅 CI PostgreSQL 16 验证，未连接 Neon/生产备份）。
- [x] 完成 R2 对象增量备份、加密快照索引与跨供应商目标适配（D6c PR #37；仅模拟/CI 验证，未连接真实服务）。
- D6c（PR #37）新增 `backup_storage.py`：本地文件系统和 S3-compatible 跨供应商备份目标适配器；新增 `r2_object_backup.py`：读取对象存储清单、按源 Key/大小/SHA-256 比较增量、对新增/变化对象使用 D6b AES-256-GCM 格式加密备份、读回解密校验，并将加密快照索引写入 D6 Backup Manifest。
- D6c 支持按源 prefix 隔离增量索引；复用旧 artifact 前会重新下载、解密并验证；单对象失败不阻断其他对象，失败时不发布不完整索引，同一 Backup Manifest 可续跑；源端删除的 Key 记录为 removed_from_source，但不删除历史备份对象。
- PR #37 GitHub Actions Run #188 / ID `46832438715`：Backend tests 195 passed / 3 skipped；PostgreSQL 16 integration/backup tests 8 passed；Frontend tests、typecheck/build 全部 success。Squash merge commit：`f65cf1ec2f4ddf03f6aa8bf404b02a1888ff7358`。
- D6c 测试使用 fake source、local destination 和 fake S3 client；没有连接真实 Cloudflare R2、Backblaze B2 或 Neon。S3-compatible adapter 仅适配已有目标，不创建 Bucket/凭证。
- D6a–D6d 已完成代码合并与 CI 验证；D6 代码阶段完成。但尚未连接真实 Neon/R2/B2，未执行生产备份/恢复，也未通过真实业务数据恢复演练验证 RPO/RTO。

- [x] 完成数据库/对象恢复执行器、完整性核对与隔离环境恢复演练自动化（D6d PR #38；仅 CI PostgreSQL 16 与本地对象存储验证，未执行生产恢复）。
- [ ] 完成切换与回滚准备，并在另行授权后执行生产迁移（D7）。
- [x] D7a：生产配置 fail-closed 校验、`/ready` 依赖就绪检查及自动化测试（PR #39 已合并；未连接真实 Neon/R2）。
- [x] D7b：生产迁移只读预检、数据清单和 JSON/Markdown 报告（PR #40 已合并；未执行生产预检，CI 结果需以 PR Checks 为准）。
- [ ] D7c：生产切换步骤、回滚方案和故障手册。
- [ ] D7d：线上验收清单、自动化冒烟测试和演练报告。

### D8b 免费额度实施边界
- Neon 仅使用 Free 套餐；不主动升级、不配置付费扩容。Free 套餐具体额度和暂停/恢复策略以创建时官方页面为准。
- Cloudflare R2 仅使用 Standard 免费额度；避免任何会引入付费的存储类别、操作或流量；定期检查用量，接近免费额度阈值时暂停上传并人工评估。
- 取消 Backblaze B2 等独立付费备份目标。使用 D6 现有加密备份能力输出到本地文件系统，再由用户手动下载/保存；不把备份密钥与备份文件放在同一位置。
- 本地备份不是自动异地灾备；免费方案不承诺生产级 RPO/RTO。Render Free 的临时文件系统仍不可作为持久化存储。
- 模型 API、域名等其他项目费用不包含在 Neon/R2 免费额度内；用户需自行控制 DashScope 调用和其他潜在费用。
- 所有云资源创建、凭证配置、生产数据读取/迁移、Render 环境变量修改及部署均继续逐项单独授权。

## 阶段 A：免费 Demo 存储架构调整

**目标**：不依赖 Cloudflare R2、Neon 或付费存储服务，让求职 Demo 默认使用 SQLite + LocalObjectStorage，同时如实提示 Render Free 的临时存储限制。PostgreSQL/R2/迁移/备份实现保留为可选扩展能力。

| 子阶段 | 分支 | 内容 | 状态 |
|---|---|---|---|
| A1 | `chore/free-demo-storage-profile-a1` | 环境模板默认值与免费 Demo 存储架构说明 | 已合并（PR #48，merge commit `3e34662383d2fac38c8f7b0a53aba250a113264b`；CI 全部成功（GitHub Actions run #47644060680）；未部署） |
| A2 | `feat/demo-runtime-safeguards-a2` | 增加 Demo 模式运行时保护，拒绝云端 DATABASE_URL / R2 选择器；保留 production fail-closed 预检 | 已合并（PR #49；CI 全部成功，GitHub Actions run #47645365491；未部署） |
| A3 | `feat/demo-corpus-seed-a3` | 六份受版本控制的演示样例文档按 Session 幂等初始化/恢复，不覆盖用户数据 | 已完成（PR #50 已合并；CI 全部成功；尚未部署） |
| A4 | `feat/demo-storage-health-a4` + `feat/demo-storage-health-ui-a4` | 后端只读状态检测、前端状态面板、恢复边界提示与 H5 适配 | 已完成（PR #51、#52 已合并；CI 全部成功；尚未部署） |
| A5a | `feat/demo-backup-core-a5a` | SQLite 一致性快照、本地对象全量备份、AES-256-GCM 加密、Manifest/SHA-256 校验及隔离恢复 CLI | 已完成（PR #53 已合并；CI 全部成功；未部署） |
| A5b | `feat/demo-backup-download-a5b` | 管理员认证保护的手动备份下载、跨进程写入屏障、一次性下载凭证与后台操作界面 | 已完成（PR #54 已合并；CI Run #47774056190 全部成功；未部署） |
| A6 | 待规划 | 全量自动化测试、文档清理与求职 Demo 验收 | 待开始 |

A1 交付边界：
- `backend/.env.example` 示例改为 `APP_ENV=demo`、`STORAGE_BACKEND=local`；SQLite 通过不设置 `DATABASE_URL` 选择。
- 新增 `docs/FREE_DEMO_STORAGE_PROFILE_A1.md`，记录免费 Demo 架构、临时存储风险、费用边界和后续阶段。
- A1 仅修改环境变量模板与文档；没有运行时代码变更、资源创建、Render 配置修改、生产数据迁移或部署。
- PR #48 已由用户确认合并；GitHub Actions run #47644060680 在GitHub Actions run #47644060680：Backend tests、Frontend typecheck/build、Storage cutover drill report 全部 success。

A2 交付边界（PR #49）：
- 新增 `APP_ENV=demo` 专属配置校验：Demo 模式要求不设置 `DATABASE_URL`，并要求 `STORAGE_BACKEND=local` 或省略该变量；意外选择 PostgreSQL/R2 时明确拒绝启动/预检。
- 保留 production/prod 模式原有 PostgreSQL/TLS + R2 fail-closed 要求；dev/test 模式行为保持原有约定。
- 新增安全的 runtime readiness 检查结果，不泄露连接串、凭证或其他秘密。
- 新增 Demo 配置、适配器选择和错误云端配置拒绝测试；补充 `docs/DEMO_RUNTIME_A2.md`。
- PR #49 已由用户确认合并。GitHub Actions run #47645365491 的 Backend tests（含 PostgreSQL migration/integration）、Frontend typecheck/build、Storage cutover drill report 三个 Job 全部 success。
- 未创建/访问 Neon 或 Cloudflare 资源，未修改 Render 环境变量，未迁移生产数据，未部署。

A3 交付边界（PR #50）：
- 六份受版本控制的 B2 Markdown 样例按 Session 幂等初始化/恢复；不覆盖用户同名上传文件，不调用外部 Provider。
- 若 SQLite 与 Session 同时丢失，需要新建 Session 后重新初始化；不能恢复旧会话、聊天历史、用户上传文件或 Trace。

A4 交付边界（PR #51、#52）：
- PR #51 新增只读接口 `GET /demo/status`，按当前 Session 检查 SQLite、本地对象存储、六份演示样例和 Embedding 状态；不自动修复、不创建数据库/目录、不调用外部 Provider。
- PR #52 在知识库管理区展示数据库、文件存储、演示样例和 Embedding 状态，展示文档计数、恢复边界和 Render Free 临时存储警告；支持手动刷新并适配 H5。
- PR #51 merge commit：`e5ff6837c1019c2728a2ab8e38aae88809e8eb81`；PR #52 merge commit：`bf1cdf9af567f13639e1e1ea5d83adcf39e91014`。
- PR #52 GitHub Actions run #47758003667：Backend tests、Frontend typecheck/build、Storage cutover drill report 三个 Job 全部 success。
- A4 仅完成代码与 CI 验证；没有部署、修改 Render 环境变量、创建云资源或迁移生产数据。Render Free 本地存储仍为临时存储。



### A5a 交付边界（PR #53）
- PR #53：[A5a: add encrypted local Demo backup and isolated restore](https://github.com/dannisikong/enterprise-knowledge-agent/pull/53)，用户已确认合并至 `main`。
- 分支：`feat/demo-backup-core-a5a`；最终 Head SHA：`b3b06e167aec52df94d8fcb4e2a6f535671d6a07`；Squash merge commit：`6bcd2e764254427cbcc684c9fa6db2dec41054d8`。
- 新增 `backend/app/storage/demo_backup.py`：通过 SQLite Backup API 生成一致性数据库快照；归档 LocalObjectStorage 全部对象；数据库与对象归档分别使用现有 AES-256-GCM 流式加密能力。
- 使用版本化 Backup Manifest 记录数据库/对象组件状态、密文大小、SHA-256、加密算法和非秘密 Key Reference；恢复时验证 Manifest、密文摘要、AES-GCM 认证、SQLite `PRAGMA quick_check` 及每个对象的大小与 SHA-256。
- 恢复仅允许写入全新隔离目录，不覆盖已有目录或线上数据；对象归档恢复逐项校验路径和成员，不调用 `tar.extractall`。CLI 拒绝非 Demo 配置、非本地对象存储或已设置的 `DATABASE_URL`。
- CLI 提供 keygen、backup、restore。备份必须在应用和其他写入进程停止时执行，保证 SQLite 与对象文件快照处于同一维护窗口；恢复结果只用于隔离验证，不会自动切换运行中的应用。
- 新增 `backend/tests/test_demo_backup.py` 与 `docs/DEMO_BACKUP_A5A.md`。测试覆盖往返恢复、空对象目录、禁止覆盖、错误密钥、密文篡改、损坏 Manifest、路径穿越和失败清理。
- GitHub Actions Run #47768021211：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47768021211，最终 `completed / success`：Backend tests 270 passed / 6 skipped；PostgreSQL migration/integration、Frontend typecheck/build、Storage cutover drill report 全部成功。
- 未创建 Neon/R2 或其他云资源，未调用 LLM/Embedding Provider，未读取/迁移生产数据，未修改 Render 环境变量或线上配置，未部署。
- A5a 是本地 CLI，不提供线上备份下载入口；A5b 仍待单独授权开发。备份包含完整数据库和用户上传文件，属于敏感数据；加密密钥必须单独保管，Render Free 本地磁盘不能作为唯一备份副本。

## 阶段 E：部署与线上验收

PR #15–#50 已合并，但线上部署/验收尚未得到确认。未经用户明确授权，不修改 Render 环境变量、不部署。

待办：
- [ ] 确认目标部署版本与 PR #15–#20 对应的 main 代码。
- [ ] 核实并配置管理员环境变量（由用户自行输入秘密）。
- [ ] 如需启用备用模型，由用户在后端环境变量配置 `FALLBACK_LLM_API_KEY`、`FALLBACK_LLM_BASE_URL`、`FALLBACK_LLM_MODEL`。
- [ ] 验证管理员登录、Cookie、CSRF、会话过期与退出。
- [ ] 验证模型错误分类、有限重试、备用模型切换及流式中断提示。
- [ ] 验证 Embedding 失败时上传可用、索引状态展示与重新索引恢复。
- [ ] 验证 ZIP 部分失败处理与错误脱敏。
- [ ] 验证 Trace 诊断事件、反馈和监控查询。
- [ ] 验证数据持久化与恢复（应在阶段 D 方案落地后进行）。
- [ ] 记录线上验收结果、时间和部署版本。

## 阶段 F：RAG 与答案质量

### 2.2 答案质量评估（PR #45 已合并）
- [x] 2.2.1：基于 B2 原有 40 道问题建立答案质量标注集，保留原始问题 ID、类别、answerable、证据锚点与来源文档；补充参考答案、原子必需事实和无答案约束（PR #45）。
- [x] 2.2.2：定义 Answer Correctness、Faithfulness、Citation Precision、Citation Coverage、Abstention Accuracy、Multi-document Completeness 的 0–1 人工复核评分规范，明确自动确定性检查与语义人工判断的边界（PR #45）。
- [x] 2.2.3：实现离线答案质量评估执行器，支持人工评分结果录入、六项指标/分类统计、确定性诊断及 JSON/Markdown 报告（PR #46 已合并）。
- [x] 2.2.4：补充评估器自动化测试，验证空评分提交、缺失题目统计以及 JSON/Markdown 报告端到端生成（PR #47 已合并；GitHub Actions Run #47613907739 全部成功）。
- [ ] 2.2.5：使用真实系统回答完成评分与报告分析；如需模型辅助评审，须先单独确认费用、模型和运行方式。


已有 B2 基准信息：
- 数据集：`backend/evaluation/b2/retrieval_dataset_b2.json`，40 条问题、6 份文档、K=5。
- Keyword：Recall@1 0.8889、Recall@3 1.0、Recall@5 1.0；Evidence Recall@1 0.8287、@3 0.9491、@5 0.9583；Evidence Complete@1 0.7778、@3 0.8889、@5 0.9167；MRR 0.9306。
- Keyword 的弱项主要为 complex（Evidence Complete@5 为 0.6）和 multi-document（0.8）。
- Vector/Hybrid 的 B2 结果已完成：Recall@1/@3/@5 分别为 Vector 0.9167/0.9722/1.0、Hybrid 0.9444/0.9722/1.0；Evidence Recall 分别为 Vector 0.8657/0.9444/1.0、Hybrid 0.8843/0.9352/1.0；Evidence Complete 分别为 Vector 0.8056/0.9167/1.0、Hybrid 0.8333/0.8889/1.0；MRR 分别为 0.9514、0.9653。

待办：
- [x] 补齐同一 B2 数据集下 Vector 和 Hybrid 的完整评估结果并与 Keyword 对比。
- [x] 对比 Recall@K、Evidence Recall@K、Evidence Complete@K、MRR、no-answer 误命中和分类别表现。
- [x] 建立答案质量评估集，评估事实正确性、证据支持度、引用有效性和拒答质量（PR #45）。
- [ ] 通过真实 Trace 与用户反馈选取优化样本。
- [ ] 每次检索/Embedding 策略变更都保留可比较的基线；更换 Embedding 模型前需规划独立索引/重新向量化。

## 阶段 G：剩余容错与工程化

候选故障场景（按真实风险与 Trace 证据排序，不要求一次性全部实现）：
- [ ] 数据库锁竞争、磁盘空间不足、读写失败。
- [ ] 并发会话消息顺序与上下文窗口超限。
- [ ] 向量索引损坏/缺失、重新索引中断。
- [ ] Reranker 不可用时的降级行为。
- [ ] 客户端断开、流式响应中断和部分答案状态。
- [ ] 请求超时、并发上限、资源保护与优雅降级。
- [ ] 引用 ID 与检索证据的一致性校验。

工程化与求职材料：
- [ ] 系统架构图、数据流与 Agent/RAG 工作流说明。
- [ ] 安全边界、威胁模型和权限设计。
- [ ] 容错策略与故障演练说明。
- [ ] 自动化测试、CI 和评估报告。
- [ ] 本地运行、环境变量、部署与恢复说明。
- [ ] README、演示脚本、关键界面截图及技术决策复盘。

## 已完成阶段索引

| 阶段/功能 | 交付记录 |
|---|---|
| 基础知识库问答、检索与引用 | 项目历史 PR 与 README |
| 多轮对话、聊天 UI、H5 导航、摘要记忆 | PR #7–#10 |
| ZIP 批量上传与文档管理 | PR #11–#12 |
| Trace、反馈与管理员监控 API | PR #13–#15 |
| 管理员监控后台登录、Dashboard、Trace 列表、诊断详情、H5 适配与自动化测试 | PR #22–#26 |
| 数据库/对象存储抽象（D1） | PR #27 |
| PostgreSQL 引擎与核心业务兼容（D2） | PR #28–#29 |
| Alembic schema migration 与 SQLite 数据迁移工具（D3） | PR #30 |
| 模型容错、Embedding 解耦、索引恢复、ZIP 部分失败、Trace 诊断 | PR #16–#20 |

## 维护规则

1. 本文档是待办状态的唯一事实来源；聊天中的清单仅用于讨论。
2. 开始任务时更新为“进行中”，并记录分支/PR。
3. PR 合并后标记为“待验收”，除非任务本身仅要求代码合并。
4. 线上部署、环境变量配置和验收必须单独记录；未验收不得写成线上完成。
5. 新待办先判断优先级、依赖和是否属于当前阶段，避免无边界扩张。
6. 每次重要进展同步更新 `PROJECT_LOG.md`；如仓库已有每日档案文件，继续沿用既有命名和目录，不重复创建同主题档案。


## 阶段 D8：生产资源准备与验证

| 子阶段 | 分支 | 内容 | 状态 |
|---|---|---|---|
| D8a | `feat/production-resource-readiness-d8a` | 生产资源拓扑、Neon/R2/独立备份目标安全配置规范；离线只读配置预检与敏感信息脱敏测试 | 已完成（PR #43 已合并；仅检查环境变量形态，不访问云服务） |

D8a 交付：
- `docs/PRODUCTION_RESOURCE_SETUP_D8A.md`：Neon PostgreSQL、私有 Cloudflare R2、独立 S3-compatible 加密备份目标的资源准备清单、最小权限原则、环境变量用途和密钥保管要求。
- `backend/app/storage/resource_preflight.py`：检查 PostgreSQL URL/TLS、R2 endpoint/凭证变量、对象前缀、Base64 32-byte 备份密钥及独立备份目标的配置形态；报告不包含连接 URL、主机名、bucket 名称或凭证值。
- `backend/tests/test_resource_preflight.py`：覆盖配置完整、缺失/错误配置、同一 R2 供应商备份目标拒绝、路径安全及敏感值不泄露。
- GitHub Actions Run #226（ID `46874899822`）最终 conclusion: success；Backend tests、PostgreSQL Alembic/16 integration、Frontend tests/typecheck/build 均通过。
- PR #43 Squash merge commit：`971af158cb53263f24f9f7ac879f896437251055`。

重要边界：D8a 预检仅证明本地进程环境变量的存在性和基本格式，不证明云资源真实存在、权限有效、网络可达或备份可恢复。未创建 Neon/R2/B2 资源，未连接真实服务，未读取/导出/迁移 Render 数据，未执行生产备份/恢复，未修改 Render 环境变量或部署。

D8b-1（PR #44）已将当前求职 Demo 的目标调整为 Neon Free + Cloudflare R2 免费额度 + 手动本地加密备份。后续 D8b-2 仅在用户单独授权后逐项创建/核验资源；任何凭证配置、生产数据访问、备份、迁移、Render 配置变更及部署仍需分别明确授权。


### A3 交付边界（PR #50）
- PR #50 已合并至 main，merge commit：`dfc5c862f8ad2734bac3ca9ef4c65eca69285abc`。
- 新增 `backend/app/services/demo_corpus_service.py`：复用 `backend/evaluation/b2/documents/` 中六份 Markdown 样例，按当前 Session + 稳定 fixture key 记录初始化状态；重复执行幂等，样例记录/分块或本地源对象缺失时可在用户显式触发后恢复。
- 新增 `POST /demo/corpus/initialize`，使用现有 Session 认证；前端知识库文档区域增加“初始化 / 恢复演示样例”操作和 Render Free 临时存储提示。
- 样例身份不依赖文件名，因此不会覆盖用户上传的同名文档；每个 Session 独立拥有自己的六份样例。
- 初始化/恢复不调用 Embedding、LLM、Reranker 或其他外部 Provider；新建/重建的 chunks 标记为 embedding pending，可先使用关键词检索。
- 新增 `backend/tests/test_demo_corpus.py`，覆盖首次导入、幂等、Session 隔离、同名用户文件保护、删除后恢复、本地对象缺失恢复及不调用 Embedding provider。
- 新增 `docs/DEMO_CORPUS_A3.md`，说明 API、恢复行为和数据丢失边界。
- GitHub Actions Run #47749471233：Backend tests、Frontend typecheck and build、Storage cutover drill report 三个 Job 全部 success。
- 本功能只恢复仓库内六份演示样例；若 SQLite 和 Session 一并丢失，需要新建 Session 重新初始化，不能恢复旧会话、聊天历史、用户上传或 Trace。
- 未创建云资源、未调用外部模型 API、未读取/迁移生产数据、未修改 Render 环境变量或部署。

### A3 后续
- A3 已完成代码合并与 CI 验证，未部署。
- A4 后端（PR #51）已合并并通过 CI；前端状态展示（PR #52）仍待完成。A4整体完成前不标记完成。
- A5：本地手动备份与恢复方案；A6：求职 Demo 端到端验收、演示流程和文档整理。


### A4 后端状态检测（PR #51）
- PR #51 已合并至 main，merge commit：`e5ff6837c1019c2728a2ab8e38aae88809e8eb81`。
- 新增只读、Session 级 `GET /demo/status`，检查 SQLite 可用性、本地对象存储可用性、六份样例初始化/源对象缺失状态及文档 Embedding 状态。
- 缺失样例源对象只报告 `needs_recovery`，不自动修复；检查不创建目录、不初始化数据库、不扫描整个文件树、不调用 Embedding/LLM 或其他外部 Provider。
- 返回 Render Free 临时存储警告，以及样例、用户上传文件、Session/聊天记录和 Embedding 的恢复边界说明。
- 新增 `backend/tests/test_demo_storage_health.py`，覆盖未初始化/已初始化样例、pending Embedding、样例源对象缺失、SQLite 缺失且不自动创建等场景。
- GitHub Actions Run #47752909699：Backend tests、Frontend typecheck and build、Storage cutover drill report 全部 `success`。
- PR #51 只完成后端状态检测；前端状态展示仍由 PR #52 完成。未部署、未修改 Render 配置。


### A5b 交付边界（PR #54）
- PR #54：[A5b: add secure administrator Demo backup download](https://github.com/dannisikong/enterprise-knowledge-agent/pull/54)，已 squash merge 至 `main`。
- 分支：`feat/demo-backup-download-a5b`；最终 Head SHA：`75aa5a0c69b394bf127ef9883655ec203bc73af5`；Squash merge commit：`531a943f4fe0fb8b38a043086a2961730f9307ba`。
- 管理后台新增手动加密备份入口与下载接口；仅允许 Demo + SQLite + LocalObjectStorage，并要求有效的 Base64 32-byte `BACKUP_ENCRYPTION_KEY`。
- 备份前通过共享/独占本地文件锁协调共享同一数据卷的 HTTP 请求，等待在途请求完成；快照期间普通请求（包括读取）短暂返回 503，等待超过 30 秒则拒绝备份。
- 备份 ZIP 包含 A5a Manifest、加密数据库和加密对象归档；下载凭证为短时、一次性 HttpOnly Cookie，不出现在 URL 或 JavaScript；采用流式下载并清理临时包。
- GitHub Actions Run #47774056190：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47774056190，最终 `completed / success`：Backend 277 passed / 6 skipped；PostgreSQL migration 成功、PostgreSQL 16 integration 17 passed；Frontend 5 tests passed、typecheck/build 成功；Storage cutover drill report passed。
- 该锁仅协调共享同一台机器/数据卷的进程，不是跨主机分布式锁；备份临时包位于本地临时文件系统，Render Free 重启/实例替换可能导致文件丢失，下载后必须另存到独立设备/介质。
- 不包含自动定时备份、云备份、在线覆盖恢复；不会调用 LLM/Embedding Provider。未创建云资源、未迁移生产数据、未修改 Render 环境变量或部署。
- A5b 已完成代码合并与 CI 验证，尚未部署/线上验收。A6（全量自动化测试、文档清理与求职 Demo 验收）仍待规划。


### A6a 自动化测试审计与覆盖缺口补齐（PR #55）
- PR #55：[A6a: audit and strengthen automated test coverage](https://github.com/dannisikong/enterprise-knowledge-agent/pull/55)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6a-coverage-audit`；PR 最终提交：`362f0f3ce2c9aa508baed595377526e6bc80bff6`；合并状态由 GitHub PR 记录确认（merged_at：2026-12-07 09:27:34 UTC）。
- 新增 `backend/tests/test_admin_backup_failures.py`：覆盖加密快照生成失败时临时目录清理、ZIP 打包失败时临时目录清理、过期一次性下载凭证拒绝及目录清理。
- 新增 `frontend/src/admin/BackupPanel.test.tsx`：覆盖备份 API 失败提示且不触发下载、生成期间禁用按钮并阻止重复请求、成功后仅触发一次下载。
- 新增 `docs/A6A_TEST_COVERAGE_AUDIT.md`：整理 Session 生命周期与隔离、上传解析、检索、Demo 运行时、加密备份、管理员备份 UI 的既有测试覆盖及剩余限制；明确未测量行覆盖率，不宣称穷尽所有 API/异常分支。
- CI Run #47785689223（PR 初始提交）和 Run #47786012533（审计文档更新后的最终提交）均完成成功；Backend tests、PostgreSQL migration/integration、Frontend Vitest/typecheck/build、Storage cutover drill report 均 success。最终 Run：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47786012533。
- 无运行时业务逻辑改动；测试使用临时本地数据和 mock，不调用真实 LLM/Embedding/Reranker，不创建付费资源，不修改 Render 配置，不部署。
- A6a 仅为测试审计与有证据的备份失败路径补测；前端仍是 Vitest/Testing Library 组件测试，不等同于真实浏览器 E2E。真实 Trace 答案质量评估 2.2.5 仍待真实数据与人工评分。
- 下一步：A6b 端到端关键流程验证；之后 A6c 文档与求职作品集收尾。仍按独立分支/PR、CI 通过后等待用户明确确认合并，不部署。


## 2026-12-07 — A6b-1 后端端到端流程测试合并完成（PR #56）

### 交付内容
- PR #56：[test: add A6b backend end-to-end flows](https://github.com/dannisikong/enterprise-knowledge-agent/pull/56)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6b-backend-e2e`；Head SHA：`0f7337b00848b7271f0a2799332f8a369e7e94ad`。
- Merge commit：`e8b87e2d41e0a9aeaaa56aeba27ae478d7ea5c29`。
- 新增 `backend/tests/test_a6b_end_to_end.py`，包含两条 API 级端到端测试：
  1. TXT 上传 → 文档列表 → Keyword 检索 → 对话流式问答 → 消息/引用持久化 → Trace 详情 → 用户反馈。
  2. ZIP 批量导入 → 文档可检索 → Session 之间文档和检索结果隔离。
- 测试使用临时 SQLite、本地对象存储和 Mock LLM stream，不调用真实 LLM/Embedding/Reranker Provider，不访问线上数据。

### CI 验证
- GitHub Actions Run #47792356431（Run #298）：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47792356431，最终 `completed / success`。
- Backend tests：success；PostgreSQL Alembic migration：success；PostgreSQL 16 integration tests：success。
- Frontend tests、typecheck/build：success。
- Storage cutover drill report：success。

### 操作边界与阶段结论
- 本 PR 只增加后端 API 端到端自动化测试，没有修改运行时业务逻辑。
- 未调用真实模型 API，未创建付费资源，未修改 Render 环境变量/线上配置，未部署，未迁移生产数据。
- A6b-1 已完成并合并；A6b-2 前后端关键交互验证、A6b-3 完整流程回归与报告仍待实施。
- A6c 文档和作品集收尾仍待实施；答案质量评估 2.2.5 仍需真实 Trace 和人工评分。


## 2026-12-07 — A6b-2 前端关键交互自动化测试合并完成（PR #57）

- PR #57：[test: cover A6b frontend upload and chat flows](https://github.com/dannisikong/enterprise-knowledge-agent/pull/57)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6b-frontend-flow`；最终提交：`d535a6d3c123456a59b5b999241dba06d3aae609`。
- 新增 `frontend/src/App.flow.test.tsx`，覆盖三个前端关键交互：
  - 文档上传成功、解析/分块提示及文档列表刷新。
  - 上传失败提示、文件输入重置和重试入口。
  - SSE 流式回答、引用标记展示及引用证据展开。
- 测试使用 mock API、内存 SSE 流和 jsdom，不访问真实后端、不调用 LLM/Embedding API、不使用付费测试服务。
- GitHub Actions Run #47801919437（Run #304）：Backend tests、Frontend typecheck and build、Storage cutover drill report 三个 Job 全部 success。
- PR 初始测试曾发现引用展开断言不符合现有 UI 交互；已调整为通过来源文档控件展开证据，并在最终提交 CI 中通过。
- 仅新增前端测试，没有修改运行时业务逻辑；未创建资源、未修改 Render 配置、未部署、未迁移生产数据。
- A6b-2 已完成并合并；下一步 A6b-3 完整流程回归与测试报告，随后 A6c 文档和求职作品集收尾。答案质量评估 2.2.5 仍需真实 Trace 和人工评分。


### A6b-3 完整流程回归与测试报告（PR #58）
- PR #58：[test: document A6b end-to-end regression coverage](https://github.com/dannisikong/enterprise-knowledge-agent/pull/58)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6b3-regression-report`；Head SHA：`53c939faf5f4b430ae39b3f76d8842ab125844ae`；Merge commit：`27c4d6822fd5072ae6bb6a21eab63d2c7941e6d9`。
- 新增 `docs/A6B_REGRESSION_REPORT.md`，汇总 PR #56 后端 API 级端到端流程、PR #57 前端上传/聊天交互，以及 A6a 管理员备份失败路径测试。
- 报告记录 TXT/ZIP 导入、检索、流式问答、消息与引用、Trace/反馈、Session 隔离、前端上传成功/失败、SSE 引用展开和备份失败处理的测试覆盖层级。
- 明确边界：前端测试为 Vitest/jsdom，不是真实浏览器 E2E；模型调用为 Mock，不代表真实 LLM/Embedding 效果；Render Free 临时文件系统不提供持久化保证；SSE 网络中断韧性和真实 Trace 答案质量评估仍未验证。
- GitHub Actions Run #47805249403：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47805249403，最终 `completed / success`；Backend tests、Frontend typecheck and build、Storage cutover drill report 三个 Job 全部 success。
- 本 PR 仅新增回归报告文档，没有新增重复测试或修改运行时逻辑；未调用真实模型 API、未创建付费资源、未修改 Render 配置、未部署、未迁移生产数据。
- A6b-3 已完成并合并。下一步 A6c：README/架构文档清理、系统数据流与安全/容错说明、5–8 分钟演示脚本和最终验收清单。答案质量评估 2.2.5 仍需真实 Trace 与人工评分。


## 2026-12-08 — A6c 工程文档与求职作品集收尾合并完成（PR #59）

### 交付内容
- PR #59：[docs: finish A6c portfolio documentation](https://github.com/dannisikong/enterprise-knowledge-agent/pull/59)，已合并至 `main`。
- 分支：`docs/a6c-portfolio-finish`；PR Head SHA：`e1eb071d120e5af8a8fd58f27d132b2e82d84f31`。
- Merge commit：`de09b9c74594676f14fed4435900a836be6dfd44`。
- README 已按当前免费 Demo 方案更新，修正 Embedding 示例为 `text-embedding-v1`，补充本地启动、测试命令及 Render Free 临时存储边界。
- 新增 `docs/ARCHITECTURE.md`：组件结构、文档入库与 RAG 查询数据流、存储边界。
- 新增 `docs/SECURITY_AND_FAILURE_MODES.md`：Session 隔离、上传限制、管理员认证/CSRF、限流、模型失败与回退、SSE 和备份限制。
- 新增 `docs/DEMO_SCRIPT.md`：5–8 分钟作品集演示流程。
- 新增 `docs/PORTFOLIO_ACCEPTANCE_CHECKLIST.md`：最终作品集验收清单。
- 更新 `docs/PROJECT_CONTEXT.md`：当前项目交接、免费 Demo 架构、已完成里程碑和剩余限制。

### 合并核验
- GitHub PR #59 状态：`closed`，`merged=true`。
- Merge commit：`de09b9c74594676f14fed4435900a836be6dfd44`。
- 本次为纯文档变更；PR 描述记录文档内容交叉核对及前端测试命令核实。此处不将 PR 合并误报为线上部署或真实模型验收。

### 操作边界与阶段结论
- 未修改应用运行时逻辑或 CI workflow。
- 未调用真实 LLM/Embedding/Reranker API，未创建付费资源，未修改 Render 环境变量/线上配置，未部署，未迁移生产数据。
- A6c 已完成并合并；A1–A6c 免费 Demo 代码与文档收尾阶段完成。
- 仍待单独处理：线上部署/验收（需用户另行授权）；答案质量评估 2.2.5（需真实 Trace 与人工评分）；基于真实 Trace/反馈的 RAG 质量优化；尚未覆盖的 SSE 中断、代理超时等故障场景。
- Render Free 临时存储限制、真实浏览器 E2E 未覆盖及真实模型质量未验证等边界继续有效。
