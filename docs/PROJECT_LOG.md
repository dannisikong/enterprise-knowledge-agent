# Enterprise Knowledge Agent — Project Log

> 项目进展档案索引。待办状态以 [PROJECT_ROADMAP.md](./PROJECT_ROADMAP.md) 为准。  
> 本文件记录阶段性摘要；每日详细记录如仓库已有独立档案目录/命名，继续沿用，不重复建立同主题文件。

## 2026-11-30 — 项目路线图归档

### 当前进度
- PR #15：管理员监控 API 已合并。
- PR #16：模型容错与备用模型已合并。
- PR #17：上传与 Embedding 解耦已合并。
- PR #18：文档索引状态持久化与恢复已合并。
- PR #19：ZIP 部分失败处理已合并。
- PR #20：Trace 诊断增强与自动化测试已合并。
- 上述 PR 的线上部署状态尚未确认；此前用户明确要求暂不部署。
- 管理员监控前端阶段 C 已完成方案讨论，确定与普通知识库放在同一仓库和前端应用中，使用独立 `/admin` 入口，不新增 Render 服务；尚未开始开发。

### 已确认的架构约定
- `/`：普通知识库聊天。
- `/admin`：管理员登录和监控后台。
- 一个 GitHub 仓库、一套前后端服务，共用后端 API 和数据层。
- 开发使用独立分支和 PR；CI/测试完成后等待用户确认合并。
- 合并与部署分别授权；不得擅自修改 Render 环境变量或部署。

### 重要风险与待办
- Render Free 当前数据目录 `/tmp/knowledge-data` 为临时存储，重启/实例替换可能丢失文档、数据库、会话和 Trace；需优先设计持久化与备份恢复。
- B2 Keyword 结果已有记录，Vector/Hybrid 完整对比仍需补齐。
- 管理员后台 C1–C5 尚待开发；认证刷新与 CSRF Token 恢复方案必须先核实现有实现。
- 其余待办、状态、优先级与依赖详见 [PROJECT_ROADMAP.md](./PROJECT_ROADMAP.md)。

### 下一步
1. 从阶段 C1 开始：管理员登录与后台基础框架。
2. 先检查当前认证路由、CORS、Cookie/CSRF、前端路由和 API 客户端，再实施。
3. 创建独立分支和 PR；完成测试后等待用户确认合并，不部署。

## 2026-11-30 — 阶段 C1 开发提交（PR #22）

### 已实现
- 新增独立 `/admin` 前端入口，普通聊天入口 `/` 保持原样。
- 新增管理员登录页、登录后后台框架和退出登录操作。
- 管理员 API 客户端使用 HttpOnly Cookie + 内存 CSRF Token，不将管理员凭证写入 LocalStorage/SessionStorage。
- 新增 `POST /admin/auth/csrf`：要求请求 Origin 精确匹配 `CORS_ORIGINS`，并验证有效会话 Cookie 后轮换 CSRF Token，以支持刷新页面后的安全恢复。
- 新增 CSRF Token 轮换、旧 Token 失效、非法 Origin 和无效会话测试。

### PR 与验证
- PR #22：`feat/admin-auth-shell-c1` → `main`。
- GitHub Actions run 46378847693：Backend tests success；Frontend typecheck/build success。
- 用户于 2026-11-30 确认 PR #22 已合并；未部署、未修改 Render 配置。

### 下一步
- PR #22 已合并；C2 Dashboard 已通过 PR #23 完成并合并。

## 2026-11-30 — 阶段 C2 Dashboard 开发（PR 待验收）

### 已实现
- 管理员登录后接入 Dashboard 页面，复用现有管理员认证和受保护的 Dashboard API。
- 新增 7/30/90 天时间范围筛选及手动刷新。
- 展示请求总量、成功率、错误率、无答案率。
- 展示每日请求趋势、请求状态分布、平均总/检索/模型耗时和用户反馈统计。
- 提供加载、请求失败重试和无数据状态；适配窄屏布局。
- 只消费已有统计 API，没有新增数据库查询或更改后端统计逻辑。

### 验收关注点
- 检查反馈 rating 的实际枚举值与正/负向归类是否完全匹配。
- CI 需通过前端 TypeScript build 和后端测试。
- 确认不同时间范围、空数据、API 401/错误等状态表现。

### 约束
- 本阶段仅提交代码和 PR；不部署、不修改 Render 环境变量。


## 2026-11-30 — 阶段 C2 Dashboard 合并完成（PR #23）

### 交付内容
- PR #23：管理员监控 Dashboard，已由用户确认合并至 main。
- 登录后台后展示请求总量、成功率、错误率、无答案率。
- 提供近 7/30/90 天切换、手动刷新、每日请求趋势、请求状态分布、平均总/检索/模型耗时和正负面反馈统计。
- 覆盖加载、错误重试、空数据和移动端响应式布局。
- 复用已有管理员 Dashboard API；未新增后端统计逻辑。

### CI 与部署
- GitHub Actions run 46410447151：Backend tests success；Frontend typecheck/build success。
- 用户确认 PR #23 已合并。
- 未部署，未修改 Render 环境变量或线上配置。

### 下一步
- 阶段 C3：Trace 列表（分页、问题搜索、状态筛选、时间范围过滤），等待用户确认后再开始。


## 2026-11-30 — 阶段 C3 Trace 列表开发与合并（PR #24）

### 已实现
- 新增管理员 Trace 列表页面，接入现有受保护的 `GET /admin/observability/traces` API。
- 支持分页（每页 20 条）、按问题关键词搜索、按状态筛选、按开始/结束日期筛选。
- 展示问题、请求状态、时间、耗时、检索数量、检索模式、模型、反馈和错误类型。
- 增加空结果、加载、请求失败重试、筛选清空及日期范围校验。
- 管理后台新增 Dashboard / Trace 记录导航，并为窄屏提供列表卡片和导航适配。
- 复用现有后端分页/筛选查询，不新增后端 API，不展示答案或检索内容（诊断详情留在 C4）。

### 验收关注点
- CI 前端 TypeScript build、后端测试全绿。
- 检查无数据、超出末页、状态筛选、关键词搜索、日期边界及管理员会话过期。
- 确认列表筛选与分页组合行为正确。

### 约束
- 本阶段仅提交代码和 PR；不部署、不修改 Render 环境变量。


### PR 合并结果
- PR #24：管理员 Trace 列表，已于 2026-11-30 合并至 main。
- Merge commit：`56668875be690ecc0ceb2e2a527720d953d00080`。
- 修复首次 CI 中 AdminApp.tsx 的换行转义问题后，最新 GitHub Actions run 46415049222：Backend tests success；Frontend typecheck/build success。
- 用户确认已合并；未部署、未修改 Render 环境变量或线上配置。

### 下一步
- C4：Trace 诊断详情，展示检索证据、模型事件、重试与备用模型切换、失败阶段及反馈；开始前仍需用户确认。


## 2026-11-30 — 阶段 C4 Trace 诊断详情开发（PR 待验收）

### 已实现
- 管理员可从 Trace 列表进入单条 Trace 诊断详情，并返回列表。
- 复用现有受保护的 `GET /admin/observability/traces/{trace_id}` API。
- 修正管理员详情服务对 `diagnostics_json` 的解析，向前端返回结构化 `diagnostics`；对旧记录、空值和损坏 JSON 提供安全默认值。
- 详情展示请求状态/时间/会话/模型/检索模式/耗时/Token 统计、用户问题与回答。
- 展示失败阶段、Provider 分类、重试次数、备用模型使用与恢复结果、模型事件时间序列。
- 展示检索片段元数据、可选采集的片段正文、回答引用来源和用户反馈。
- 未启用正文采集时明确提示“未采集”，不把缺失数据当作空证据或伪造正文。
- 不新增采集范围，不将 API Key、Prompt 或内部堆栈加入详情响应；仍受现有管理员认证与 CSRF 保护。

### 测试关注点
- 管理员详情 API 的 diagnostics JSON 解析、旧记录/损坏 JSON 兼容。
- 备用模型成功/失败、重试事件、错误 Trace、无答案 Trace、缺少检索正文、无反馈等状态。
- 前端详情加载、404/401、重试、窄屏布局和返回列表。

### 约束
- 本阶段仅提交代码和 PR；不部署、不修改 Render 环境变量。


## 2026-11-30 — 阶段 C4 Trace 诊断详情合并完成（PR #25）

### 交付内容
- PR #25：管理员 Trace 诊断详情，已由用户确认合并至 main。
- 从 Trace 列表进入单条详情并返回列表，复用现有受保护的 Trace Detail API。
- 管理员详情服务将 `diagnostics_json` 解码为结构化诊断数据，并兼容空值、损坏 JSON 与历史记录。
- 展示请求元数据、耗时、检索配置、用户问题与回答、故障分类、重试/备用模型恢复摘要及模型事件时间线。
- 展示检索片段元数据、可选采集的片段正文、回答来源和用户反馈；未采集的正文明确标注缺失。
- 保持既有管理员认证和 CSRF 保护；未扩大 Trace 数据采集范围，不暴露密钥或内部堆栈。

### CI 与部署
- 用户确认 PR #25 已合并。
- CI 已执行完成：Backend tests success；Frontend typecheck/build success。
- 未部署，未修改 Render 环境变量或线上配置。

### 下一步
- 阶段 C5：H5 适配与自动化测试，重点检查管理员后台在窄屏下的导航、列表、详情和关键交互。
- C 阶段完成后，再结合部署授权与持久化方案安排线上验收；不得默认部署。


## 2026-12-01 — 阶段 C5 H5 适配与自动化测试合并完成（PR #26）

### 交付内容
- PR #26：管理员后台 H5 适配与自动化测试，已由用户确认合并至 main。
- 管理后台导航增加语义化导航标签和当前页面状态；移动端侧栏调整为适合触控的双列导航，退出登录入口在窄屏下保持可见。
- 优化移动端主内容区、安全区间距、Dashboard 操作区、Trace 筛选/分页及详情布局，并补充极窄屏样式。
- 引入 Vitest、jsdom 和 Testing Library，新增管理员后台组件测试，覆盖导航/退出入口、Dashboard 指标与时间范围切换、Trace 列表进入诊断详情。
- 将前端组件测试纳入 GitHub Actions CI。

### PR 与验证
- PR #26：[`feat(admin): improve mobile admin experience and tests`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/26)，分支 `feat/admin-mobile-c5`。
- 最新 GitHub Actions run 46559530392：Backend tests、Frontend tests、Frontend typecheck 和 build 全部 success。
- 用户于 2026-12-01 确认 PR #26 已合并。
- Merge commit：`e667c96e26a5824239e20e17f1818ae62ef00b77`。
- 未部署，未修改 Render 环境变量或线上配置。

### 阶段 C 结论
- C1–C5 均已完成并合并；管理员后台代码具备登录、Dashboard、Trace 列表与诊断详情、H5 适配和基础自动化测试。
- 代码合并不代表线上可用；当前 Render 环境尚未部署这批管理员后台改动。
- 阶段 C 结束。下一步优先梳理部署/线上验收与持久化方案的依赖关系；任何 Render 部署、环境变量或付费资源变更均需用户另行明确授权。


## 2026-12-01 — 阶段 D1 存储抽象合并完成（PR #27）

### 交付内容
- PR #27：[`feat(storage): introduce database and object storage abstractions (D1)`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/27)，已合并至 `main`。
- Merge commit：`c52af3b0e3d922fb7c411514657d2a69df44b912`。
- 新增统一 SQLite 连接工厂 `connect_sqlite`，保留现有 sqlite3 行为、`sqlite3.Row` 和本地数据目录兼容。
- 新增 `ObjectStorage` Protocol（`put/get/delete/list`）及 `LocalObjectStorage` 本地实现，包含 key 路径遍历防护。
- 文档上传、读取/解析、删除和过期 Session 清理改为通过对象存储抽象；PDF/DOCX 解析改为从 bytes 读取。
- Session、Conversation、管理员认证、Observability 和 Document 等服务统一使用数据库连接入口。
- 新增存储适配器测试。

### CI 与部署边界
- PR #27 GitHub Actions run 46588046622：Backend tests、Frontend tests、Frontend build 全部 success。
- 用户于 2026-12-01 确认 PR #27 已合并。
- 本次仅完成 D1 代码合并；没有创建 Neon/R2 资源，没有修改 Render 环境变量，没有迁移线上数据，也没有部署。

### 当前阶段与下一步
- 阶段 D1 已完成；D2–D7 尚未开始。
- 下一步 D2：引入 SQLAlchemy 2.x 与 psycopg 3，完成 PostgreSQL 适配、连接池/事务行为及 SQLite/PostgreSQL 双数据库测试。
- 继续保留本地 SQLite 与 LocalObjectStorage；D2 不创建云资源、不执行生产迁移或部署。
- D2 开发前先提交详细实施计划与分支/PR范围，等待用户确认。


## 2026-12-01 — 阶段 D2 PostgreSQL 引擎适配基础合并（PR #28）

### 交付内容
- PR #28：[`feat(storage): add SQLAlchemy PostgreSQL engine adapter (D2)`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/28)，已由用户确认合并至 `main`。
- 分支：`feat/postgres-adapter-d2`；Head SHA：`7acb25e662bf7fb96c50f4732f42281be487d07b`。
- Squash merge commit：`f7bce72520dda183ceb0728b36056074c210d649`。
- 引入 SQLAlchemy 2.x 与 psycopg 3；新增 `DATABASE_URL` 读取及 `postgres://` / `postgresql://` 驱动规范化。
- 新增 SQLite/PostgreSQL SQLAlchemy Engine 创建入口；PostgreSQL 配置连接池、pool pre-ping、连接超时；SQLite 继续沿用原有 sqlite3 连接 API，并提供 SQLAlchemy 连接事务边界。
- 新增连接层测试，覆盖本地 SQLite 默认配置、命名行行为、事务回滚、外键约束、PostgreSQL 驱动/连接池配置和不支持的数据库类型。

### CI 与边界
- GitHub Actions run #135（ID `46594205853`）：Backend tests、Frontend tests、Frontend build 全部 success。
- 本 PR 仅建立 PostgreSQL 引擎与连接层基础；现有业务服务仍使用 legacy sqlite3 API，并包含 SQLite 专属 SQL，尚未完成业务查询跨数据库兼容，也未连接真实 PostgreSQL/Neon 做端到端联调。
- 用户于 2026-12-01 明确确认合并；Squash merge 已成功。
- 未创建 Neon/R2 资源，未修改 Render 环境变量，未迁移生产数据，未部署。

### 下一步
- D2 后续工作：完成业务服务的跨数据库 SQL/事务适配，并在独立 PostgreSQL 测试实例上验证；只有测试通过后，才能宣称应用具备完整 PostgreSQL 兼容性。
- D3 再实施 Alembic schema migration 与 SQLite 数据导入/完整性校验。所有云资源、生产迁移、环境变量和部署仍需另行授权。


## 2026-12-01 — 阶段 D2 核心业务 PostgreSQL 兼容合并完成（PR #29）

### 交付内容
- PR #29：[PostgreSQL 核心业务兼容与集成测试](https://github.com/dannisikong/enterprise-knowledge-agent/pull/29)，用户确认后已 Squash merge 至 `main`。
- Merge commit：`def81bf3c19ebede6694a7c6024debfb5244a127`。
- 将 Document、Session、Conversation、Observability、Admin Auth 等核心服务接入统一数据库兼容连接边界；本地未设置 `DATABASE_URL` 时继续使用 SQLite，PostgreSQL 使用 SQLAlchemy 2.x / psycopg 3。
- 兼容消息历史 `rowid`、`PRAGMA table_info`、`INSERT OR REPLACE`、SQLite 标量 `MAX(a, b)` 和 `AUTOINCREMENT` 等方言差异；保留服务层现有调用方式和事务边界。
- GitHub Actions 增加 PostgreSQL 16 service container，并执行真实 PostgreSQL 集成测试，覆盖核心表初始化、Session、会话消息/摘要、Trace/反馈/Dashboard 和管理员认证。

### CI 验证
- GitHub Actions run #141 / ID `46601231707`：全部成功。
- SQLite 后端测试：127 passed，1 skipped。
- PostgreSQL 16 集成测试：1 passed。
- 前端 typecheck/build：成功。

### 边界与风险
- D2 核心服务跨数据库兼容已由 CI 的 PostgreSQL 16 实例验证；这不等于已连接 Neon 或完成生产切换。
- Schema 仍由当前服务初始化逻辑管理，后续 D3 将引入 Alembic 并建立正式 schema migration 生命周期。
- 尚未创建 Neon/R2 资源，未迁移生产数据，未修改 Render 环境变量，未部署。
- Embedding 模型、向量序列化格式、检索行为和 API 契约均未在本阶段改变。

### 下一步
- D3：Alembic schema migrations、数据库 schema 版本管理、SQLite 数据导出/导入与数据完整性校验。
- D3 仍先在本地/CI 环境开发与测试；Neon 资源创建、付费资源、生产数据迁移和部署必须另行取得用户明确授权。


## 2026-12-01 — 阶段 D3 Alembic 与 SQLite 数据迁移工具合并完成（PR #30）

### 交付内容
- PR #30：[Alembic migrations and SQLite data transfer](https://github.com/dannisikong/enterprise-knowledge-agent/pull/30)，已由用户确认并 Squash merge 至 `main`。
- Merge commit：`33bd3c82f21bffed54aacaacbc68dfb08d33e1ed`。
- 引入 Alembic schema migration 生命周期；初始迁移可为新库创建表/索引，并以增量方式接管受支持的旧 SQLite/PostgreSQL schema，不自动执行破坏性数据改写。
- 新增 SQLite 数据导出工具：按表输出 JSONL 与 manifest，记录行数和 SHA-256；导出前执行 SQLite integrity check，源 SQLite 数据库保持不变。
- 新增 SQLite bundle 导入工具，支持 SQLite/PostgreSQL 目标库、事务式写入、冲突安全插入、重复执行、逐表行数和内容摘要验证；校验失败会回滚事务。
- 保留原有序列化 Embedding 向量，不重新向量化、不改变 Embedding 模型或检索行为。
- 新增 `docs/DATABASE_MIGRATION.md`，说明迁移命令、边界和安全注意事项。

### CI 验证
- 最新 GitHub Actions run #146 / ID `46606531127`：Backend 130 passed / 2 skipped；PostgreSQL 16 集成测试 2 passed；Frontend tests、typecheck 和 build 全部成功。
- 验证覆盖新 SQLite schema、旧 schema 接管、导出/导入完整性、重复执行及 PostgreSQL 16 Alembic/import 集成路径。

### 边界与风险
- PR #30 仅提供迁移代码和工具，不代表已连接 Neon 或完成生产数据迁移。
- SQLite bundle 只包含关系型数据；上传的 PDF/DOCX/TXT 原始文件不在 bundle 中，后续 D4/D5 通过 R2 对象迁移处理。
- 尚未创建 Neon/R2 资源，未修改 Render 环境变量，未迁移生产数据，未部署。
- 生产连接串不得提交到仓库或发送到聊天；生产导出/导入必须安排停写窗口、备份、校验和回滚步骤，并另行取得用户授权。

### 下一步
- D3 已完成。下一阶段 D4：实现 Cloudflare R2 S3-compatible 对象存储适配，保留 LocalObjectStorage，覆盖私有对象、随机安全 key、读写删除、权限隔离和失败补偿测试。
- D4 仍仅做代码与 CI；不创建 R2 bucket、不创建付费资源、不迁移线上文件、不修改 Render 配置、不部署。开始 D4 前先提交具体方案和分支/PR计划，等待用户确认。


## 2026-12-01 — 阶段 D4 Cloudflare R2 对象存储适配合并完成（PR #31）

### 交付内容
- PR #31：[Cloudflare R2 object storage adapter](https://github.com/dannisikong/enterprise-knowledge-agent/pull/31)，已由用户确认并 Squash merge 至 `main`。
- Merge commit：`bccfa412f30d98ddafe40cbd322bf2b882a08dae`。
- 新增基于 boto3 的 `R2ObjectStorage`，适配 Cloudflare R2 的 S3-compatible API；保留 `LocalObjectStorage`，默认仍为本地存储，只有显式设置 `STORAGE_BACKEND=r2` 才启用 R2。
- 支持上传、下载、删除、对象存在性检查和分页列举；支持可选 key prefix，校验 HTTPS endpoint、对象 Key 路径安全与长度。
- 使用随机文档 ID 和扩展名生成对象 Key，不以用户原始文件名作为对象路径；不设置公开 ACL、不创建 Bucket、不生成公开 URL。
- 对 SDK/provider 错误进行安全封装；对象存储上传失败映射为可重试的安全 503；上传失败补偿为 best-effort，不覆盖原始异常。
- 逻辑删除和过期 Session 清理在 R2 暂时不可用时仍可继续，不在等待远端对象存储期间持有数据库连接/事务；遗留对象核对与清理交由 D5。
- 新增 fake S3 client 测试，覆盖对象读写删除、分页、缺失对象、provider 错误、安全 Key、配置选择、HTTPS 校验、Session 隔离及清理故障；新增 `docs/R2_OBJECT_STORAGE.md` 配置与安全说明。

### CI 验证
- GitHub Actions run [46610289242](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/46610289242)：Backend tests 152 passed / 2 skipped；PostgreSQL 16 integration tests 2 passed；Frontend tests、typecheck/build 全部成功。
- CI 使用 fake S3 client，不访问真实 Cloudflare R2。

### 边界与风险
- PR #31 已合并；Squash merge commit：`bccfa412f30d98ddafe40cbd322bf2b882a08dae`。
- 尚未创建 R2 Bucket 或 API Token，未连接真实 R2，未迁移现有线上文件。
- 未修改 Render 环境变量、未创建付费资源、未部署。
- 生产启用 R2 前仍需用户另行授权并配置受保护的环境变量；当前本地/线上默认存储行为不变。
- 对象孤儿清单、源文件迁移、manifest/checksum、幂等迁移与失败恢复仍属于 D5。

### 下一步
- D4 已完成。下一阶段 D5：实现 SQLite 关系数据与 R2 对象文件迁移工具，设计 manifest、SHA-256 校验、幂等执行、失败续跑/回滚和迁移后对账。
- D5 开发前先提交详细实施方案和分支/PR计划，等待用户确认；不创建云资源、不执行线上迁移、不修改 Render 配置、不部署。


## 2026-12-01 — D5a 迁移 Manifest 基础框架合并（PR #32）

### 交付内容
- PR #32：[`feat(storage): add durable migration manifest framework`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/32)，用户确认已合并至 main。
- 新增 `backend/app/storage/migration_manifest.py`：版本化 JSON Manifest、原子文件写入、迁移状态与恢复记录。
- 记录数据库导出/导入验证状态，以及每个对象的源/目标 Key、大小、SHA-256、迁移状态和安全错误摘要。
- 新增流式 SHA-256 文件计算，使用有界内存。
- 新增 `backend/tests/test_migration_manifest.py` 覆盖 Manifest 创建/加载、已验证完成状态、拒绝未验证导入报告和文件 checksum。
- Merge commit：`4d871eda609eae5c45dfc6da24573c0d5b75ac98`。

### 当前边界
- 本 PR 仅完成 D5 的 Manifest 和数据库阶段记录基础，不代表完整迁移工具已经完成。
- R2 文件批量传输、幂等上传/断点续传执行器、迁移后数据库与对象对账、孤儿对象/缺失对象报告仍待 PR #33/#34。
- 未创建 Neon/R2 资源，未迁移生产数据，未修改 Render 环境变量，未部署。
- CI 状态需以 PR #32 的 GitHub Checks 页面为准；当前档案不将未核实的 CI 结果标记为通过。

### 下一步
- D5b：实现本地文件到 R2 的批量迁移、SHA-256 校验、幂等和断点续传。
- D5c：实现迁移后对账、失败恢复和完整迁移报告。


## 2026-12-01 — D5b 本地文件到 R2 迁移执行器合并完成（PR #33）

### 交付内容
- PR #33：[feat(storage): add resumable local-to-R2 file migration (D5b)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/33)，用户已确认合并至 `main`。
- 分支：`feat/r2-file-migration-d5b`。
- Merge commit：`97408ff40cb749495c3755e13f90f4fe9676ebce`。
- 新增 `backend/app/storage/r2_file_migration.py` 迁移 CLI：从配置的源数据库读取文档元数据，按现有 `{document_id}{lowercase_extension}` Key 规则定位本地原始文件。
- 对源文件执行大小元数据检查和 SHA-256 计算；上传到对象存储后读回目标对象，重新核对文件大小和 SHA-256，仅校验成功才标记为 `verified`。
- 复用 D5a Manifest 记录对象迁移进度；已验证对象在重跑时会重新读取目标对象，内容仍一致则跳过，目标对象缺失或不一致则重新上传。
- 记录源文件缺失、大小不匹配、校验失败和迁移异常；单文件失败不阻断后续文件。失败重试会覆盖之前的成功状态，避免 Manifest 保留错误的 verified 结果。
- 新增 `docs/R2_FILE_MIGRATION_D5B.md`，说明 SQLite/PostgreSQL 源数据库运行方式、R2 环境变量前置条件、重跑恢复方式与安全边界。
- 源文件不删除、不修改；不改文档元数据、Embedding、检索或聊天行为。

### CI 验证
- GitHub Actions Run #168 / ID `46618913257`：Backend tests 163 passed / 2 skipped；PostgreSQL 16 integration tests 2 passed；Frontend tests、typecheck 和 build 全部 success。

### 边界与风险
- 自动化测试使用内存对象存储模拟器，未访问真实 Cloudflare R2。
- 未创建 R2 Bucket/API Token，未迁移生产文件，未修改 Render 环境变量，未部署。
- 迁移执行要求源数据库与本地文件目录来自一致快照；并发上传/删除不属于当前工具的处理范围。
- 不得在 D5c 对账、备份/恢复验证和单独授权的生产切换前删除本地原始文件。

### 下一步
- D5b 已完成代码合并。下一阶段 D5c：核对数据库文档记录与 R2 对象清单，识别孤儿对象、缺失文件、大小/Checksum 不一致，输出可审计的迁移对账报告；开发仍仅限代码与 CI，不连接真实 R2、不迁移生产数据、不部署。


## 2026-12-02 — D5c 数据库与 R2 对账工具合并完成（PR #34）

### 交付内容
- PR #34：[feat(storage): add database and R2 reconciliation (D5c)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/34)，已合并至 `main`。
- 分支：`feat/storage-reconciliation-d5c`。
- Merge commit：`37540b657ce901f173ce875f790a47ee890e416c`。
- 新增 `backend/app/storage/storage_reconciliation.py`：只读比较数据库文档记录、对象存储 Key/内容及可选 D5 Migration Manifest。
- 可识别缺失对象、孤儿对象、文件大小不一致、SHA-256 不一致、Manifest 缺失/未验证及对象读取失败；生成 JSON 与 Markdown 对账报告。
- 对象清单读取失败时不推断孤儿对象；单对象读取失败不会阻断其他对象核验；provider 异常输出安全错误类别。
- 不把 R2 ETag 当作 SHA-256；不修改数据库、对象或 Manifest，不执行自动修复或删除。
- 新增 `docs/STORAGE_RECONCILIATION_D5C.md`，说明运行方式、报告状态、安全边界与限制。

### CI 验证
- 修复提交：`4241af4724e958107855bce0f4d5e74aac12a331`。
- GitHub Actions run [46793076447](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/46793076447)（Run #173）：Backend tests、PostgreSQL Alembic/integration tests、Frontend tests、Frontend typecheck/build 全部 success。
- 初次 CI 的失败来自测试 fixture 长度设置不一致，已修正后重新运行，全套 CI 通过。

### 阶段 D5 结论与边界
- D5a Manifest、D5b 本地文件到 R2 迁移执行器、D5c 数据库/对象只读对账均已合并；D5 代码阶段完成。
- 自动化测试使用内存对象存储模拟器/CI PostgreSQL，不代表已连接真实 R2 或 Neon。
- 尚未创建 Neon/R2 生产资源、未迁移生产数据库或文件、未修改 Render 环境变量、未部署。
- 迁移前仍需确保数据库与文件来自一致快照；对账报告必须完整且无未解决问题后，才能考虑后续切换。不得据此删除源文件或自动清理孤儿对象。

### 下一步
- D6：独立备份与恢复机制。覆盖 PostgreSQL 备份、R2 对象备份/清单、加密、跨供应商副本、保留策略、完整性校验和恢复演练。
- D6 仍先做代码、文档与 CI；不创建云资源、不执行生产备份、不修改 Render 配置、不部署。开始前先提交实施方案和分支/PR计划，等待用户确认。


## 2026-12-02 — D6a 备份 Manifest 基础框架合并完成（PR #35）

### 交付内容
- PR #35：[`feat(storage): add backup manifest foundation (D6a)`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/35)，用户确认后已合并至 `main`。
- 分支：`feat/backup-manifest-d6a`；Head SHA：`07d9828de0b36ca4ef85d813852110e66bd4580e`。
- Merge commit：`520690a539ee20dec5e09c56543d721397ffb86c`。
- 新增 `backend/app/storage/backup_manifest.py`：版本化 `BackupManifest`，独立于 D5 Migration Manifest，记录单次备份任务的 backup_id、时间、状态、来源/目标标识、数据库/对象组件状态、artifact 数量、文件位置/大小/SHA-256、加密状态、外部 key reference、保留策略和安全错误码。
- 支持 create/load/start、组件和 artifact 状态更新、加密元数据记录、错误记录与 finish 汇总；JSON 文件通过临时文件、flush/fsync 和原子替换写入。
- 备份完成状态要求数据库和对象组件均完成、整体加密状态为 encrypted，且所有 artifact 均已加密；未满足时按进度标记 partial 或 failed。
- 新增 `backend/tests/test_backup_manifest.py` 与 `docs/BACKUP_MANIFEST_D6A.md`。

### CI 验证
- GitHub Actions run [46801612020](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/46801612020)（Run #177）：Backend tests、PostgreSQL Alembic/integration tests、Frontend tests、Frontend typecheck/build 全部 success。
- 测试覆盖创建/加载/续接、加密 artifact、completed/partial/failed、凭证/URL 拦截、SHA-256/保留策略校验、原子 JSON 输出及已完成任务不可重启。

### 边界与风险
- 本 PR 仅实现备份元数据与生命周期记录；不执行 `pg_dump`、R2 读取/上传、加密、保留策略删除或恢复。
- Manifest 不保存数据库连接 URL、访问凭证或加密密钥材料；只记录安全标识和外部 key reference。
- 未创建 Neon/R2/B2 等云资源，未执行生产备份或数据迁移，未修改 Render 环境变量，未部署。

### 下一步
- D6a 已完成。下一阶段 D6b：实现 PostgreSQL 备份执行器，重点是安全调用 `pg_dump`、输出加密、SHA-256/大小校验、失败状态写回 Backup Manifest，以及可测试的备份目标存储接口。
- D6b 仍先在本地/CI 与 PostgreSQL 测试容器中开发，不连接真实 Neon、不创建云资源、不执行生产备份、不修改 Render 配置、不部署；开始前先提交具体实施方案与分支/PR计划，等待用户确认。


## 2026-12-02 — D6b PostgreSQL 备份执行器合并完成（PR #36）

### 交付内容
- PR #36：[PostgreSQL Backup Executor](https://github.com/dannisikong/enterprise-knowledge-agent/pull/36)，用户确认后已 Squash merge 至 `main`。
- 分支：`feat/postgres-backup-d6b`；Head SHA：`4623f39fe087209649d068c30d9d0b5d49915275`。
- Merge commit：`fdd7d22070be4fd50f56e5ada6a92656b2a67748`。
- 新增 `backend/app/storage/postgres_backup.py`：调用 PostgreSQL `pg_dump` custom format，并将 stdout 流式传入 AES-256-GCM 加密；不在磁盘生成明文 dump。
- 数据库密码通过权限为 0600 的短时 `PGPASSFILE` 传给 libpq；`pg_dump` 使用参数数组、`shell=False` 和最小化子进程环境，不继承 `DATABASE_URL` 或 `PGPASSWORD`，密码不进入命令参数、日志或 Backup Manifest。
- 加密 artifact 记录 SHA-256、大小、加密算法和外部密钥引用，并写入 D6 Backup Manifest；新增认证解密能力供后续恢复流程使用。
- 新增本地备份存储适配器，原子发布且拒绝覆盖已有 artifact；失败时写入安全错误码。
- 新增 `backend/tests/test_postgres_backup.py` 与 `docs/POSTGRES_BACKUP_D6B.md`。

### CI 验证
- GitHub Actions Run #184（ID `46830406724`）：Backend tests **184 passed / 3 skipped**。
- PostgreSQL 16 集成与备份往返测试 **8 passed**，包含真实 `pg_dump`、AES-GCM 解密和 `pg_restore --list` 检查。
- Frontend tests、TypeScript typecheck 和 build 全部 success。

### 边界与风险
- D6b 只完成 PostgreSQL 数据库备份组件，不代表 D6 完整备份/恢复流程已完成；R2 对象备份、跨供应商副本、恢复与演练仍待 D6c/D6d。
- 本地备份适配器用于开发/CI；尚未接入 Backblaze B2 或其他跨供应商目标。
- 未连接真实 Neon/R2，未创建云资源或付费服务，未执行生产备份/恢复，未修改 Render 环境变量，未部署。
- 加密密钥必须由用户在受保护的外部配置/密钥管理中保管，不能提交仓库或与备份放在同一位置；密钥丢失将导致备份无法解密。

### 下一步
- D6b 已完成代码合并与 CI 验证。下一阶段 D6c：实现 R2 对象增量备份、对象清单与 SHA-256 校验，并抽象跨供应商备份目标；继续只使用模拟/测试存储，不创建真实云资源、不执行生产备份、不修改 Render 配置、不部署。


## 2026-12-02 — D6c R2 对象增量备份合并完成（PR #37）

### 交付内容
- PR #37：[Incremental encrypted R2 object backup (D6c)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/37)，用户确认后已 Squash merge 至 `main`。
- 分支：`feat/r2-backup-d6c`；Head SHA：`733a8e5430e2567a1d31ed7f7ee0c2cf1249b04a`。
- Merge commit：`f65cf1ec2f4ddf03f6aa8bf404b02a1888ff7358`。
- 新增 `backend/app/storage/backup_storage.py`：备份目标协议、本地文件系统适配器，以及面向独立供应商（如 Backblaze B2）的 S3-compatible 目标适配器；支持对象上传、下载、存在性检查和分页列举，拒绝默认覆盖已有 artifact，并校验 HTTPS endpoint。
- 新增 `backend/app/storage/r2_object_backup.py`：读取对象源清单，按源 Key、大小和 SHA-256 与上次加密快照索引比较；新增/变化对象使用 D6b AES-256-GCM 格式加密后写入目标端，读回并认证解密，校验明文大小与 SHA-256。
- 备份 Manifest 记录加密 artifact 的实际存储大小和 ciphertext SHA-256；快照索引自身也加密、读回校验，并记录在 D6 Backup Manifest 中。
- 增量索引按源 prefix 隔离。复用旧 artifact 前会重新下载、解密和验证，防止目标端对象损坏后被错误复用。
- 单对象失败不阻断其他对象；失败时不发布不完整快照索引；可使用同一个仍在运行的 Backup Manifest/backup_id 续跑。源端已删除对象会记录为 removed_from_source，但不会删除历史备份副本。
- 新增 `backend/tests/test_r2_object_backup.py` 和 `docs/R2_OBJECT_BACKUP_D6C.md`，覆盖增量复用、变化/删除识别、加密读回、单对象故障、断点续跑、损坏artifact、prefix隔离及 S3-compatible 适配器。

### CI 验证
- GitHub Actions Run #188 / ID `46832438715`：Backend tests **195 passed / 3 skipped**；PostgreSQL 16 integration/backup tests **8 passed**；Frontend tests、typecheck 和 build 全部 success。

### 边界与风险
- CI 使用 fake object source、local destination 和 fake S3 client；没有连接真实 Cloudflare R2、Backblaze B2 或 Neon。
- S3-compatible adapter 只适配已存在的目标 Bucket，不创建资源或凭证；未配置真实跨供应商备份。
- 未执行生产备份或恢复，未修改 Render 环境变量，未部署。
- D6c 仅完成对象备份组件；完整数据库/对象恢复编排、恢复后核对和隔离环境恢复演练仍待 D6d。保留策略执行和历史备份清理不由本 PR 自动执行。

### 下一步
- D6a–D6c 已完成代码合并和 CI 验证。下一阶段 D6d：实现 PostgreSQL 与对象文件的恢复流程、恢复后数据库/对象/Manifest 完整性核对，以及仅针对隔离测试环境的端到端恢复演练。
- D6d 仍先在本地/CI 和临时测试资源模拟环境中开发；生产恢复、真实云资源创建、Render 配置修改和部署均需另行明确授权。


## 2026-12-02 — D6d 隔离恢复与演练能力合并完成（PR #38）

### 交付内容
- PR #38：[feat(storage): add isolated backup restore drills (D6d)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/38)，用户已确认合并至 `main`。
- 分支：`feat/restore-drill-d6d`；Head SHA：`3b44af486ab13ae48a6f38b5c0dcdb8a220dd460`。
- Merge commit：`bf7a3ea5bbf49d4162b345d8482d4e213265f9c6`。
- 新增 `backend/app/storage/restore_drill.py`：实现加密 PostgreSQL 备份恢复与 R2 对象快照恢复。
- PostgreSQL 恢复前先核对加密 artifact 的大小和 SHA-256，再进行 AES-256-GCM 认证解密；只允许目标数据库名以 `eka_restore_` 开头，默认仅允许 loopback 主机，并拒绝已有 public 表的非空数据库。使用 `pg_restore --exit-on-error --single-transaction --no-owner --no-acl`，数据库密码通过权限为 0600 的临时 PGPASSFILE 提供，不进入命令参数或日志。
- 对象恢复要求目标 prefix 为空；先验证加密快照索引，再逐对象解密并校验明文大小与 SHA-256；校验对象 Key，单对象失败不阻断其他对象，但结果会标记为 partial。
- 新增恢复演练报告，记录数据库表清单/数量、对象恢复数量、失败类别、恢复耗时及开始恢复时的备份年龄。只有数据库和对象两个组件都成功才报告 completed。
- 新增 `backend/tests/test_restore_drill.py` 与 `docs/RESTORE_DRILL_D6D.md`，覆盖对象快照恢复、错误密钥、损坏索引、路径穿越、非空目标拒绝、数据库凭证保护，以及 PostgreSQL 16 的实际备份—加密—解密—恢复—行数据核验闭环。
- CI 将 PostgreSQL 客户端固定为 PostgreSQL 16，避免 pg_dump 客户端版本高于 CI PostgreSQL 服务端导致的兼容问题。

### CI 验证
- GitHub Actions Run #195 / ID `46836781285`：Backend tests、PostgreSQL Alembic/integration tests（包含真实 pg_dump/pg_restore 隔离恢复演练）、Frontend tests、Frontend typecheck/build 全部 success。
- 最终 CI commit：`3b44af486ab13ae48a6f38b5c0dcdb8a220dd460`。

### 边界与风险
- PostgreSQL 恢复测试使用 CI 临时 PostgreSQL 16 服务和新建的隔离测试数据库；对象恢复使用本地存储适配器。未连接真实 Neon、Cloudflare R2 或 Backblaze B2。
- 恢复工具不会创建/删除数据库，不修改源数据库或源对象；失败的隔离目标需由演练操作者丢弃后重新创建。
- RPO 24 小时、RTO 4 小时仍是目标值；CI 演练不能替代生产环境定期恢复演练，报告中的备份年龄和恢复耗时也不能单独证明真实业务 RPO/RTO。
- 未创建云资源或付费服务，未执行生产备份/恢复，未修改 Render 环境变量，未部署。

### 阶段结论与下一步
- D6a–D6d 均已合并，独立备份与隔离恢复的代码实现阶段完成。
- D6 的生产运行能力仍待后续授权：配置真实跨供应商备份目标与密钥管理、连接 Neon/R2、执行首轮生产备份并完成隔离恢复演练。
- 下一阶段 D7：整理生产切换、环境变量、健康检查、回滚与故障手册；先提供方案并等待用户确认。生产资源创建、生产数据迁移、Render 配置修改和部署仍需单独授权。


## 2026-12-02 — D7a 生产配置预检与就绪检查（开发中）

### 当前进度
- 已按 D7 方案启动独立分支 `feat/storage-cutover-preflight-d7a`。
- 新增生产配置预检：仅当 `APP_ENV=production`（或 `prod`）时，要求 PostgreSQL + TLS 和显式 R2 配置；开发/测试环境继续使用现有 SQLite/本地文件默认值。
- 新增 `GET /ready`：独立于现有 `GET /health` 存活检查，执行数据库 `SELECT 1` 与对象存储访问检查；R2 使用 `HeadBucket`，不返回原始 provider 异常或凭证。
- 新增 D7a 配置说明 `docs/PRODUCTION_STORAGE_PREFLIGHT_D7A.md` 和自动化测试。
- 生产预检不会要求 Web 进程持有独立备份目标凭证或备份加密密钥；备份凭证属于独立运维任务。
- 当前尚未完成 CI 验证，PR 尚未创建；Roadmap 将 D7 标记为进行中。

### 安全与操作边界
- 未创建 Neon、Cloudflare R2 或独立备份资源。
- 未连接真实 Neon/R2；R2 检查仅通过 fake client 测试。
- 未读取、导出或迁移生产数据。
- 未修改 Render 环境变量、线上配置或部署。
- 本 PR 合并前不会更新线上存储模式；未来生产启用还需要单独授权。


## 2026-12-02 — D7a 生产配置预检与就绪检查合并完成（PR #39）

### 交付内容
- PR #39：[feat(storage): add production preflight and readiness checks (D7a)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/39)，已 Squash merge 至 `main`。
- 分支：`feat/storage-cutover-preflight-d7a`；Head SHA：`ce50b4df1e9b09fcb14c650f72b33d76288180e3`。
- Merge commit：`255f596150f157f1d4e7ada9a030d362ddc8c391`。
- 生产模式（`APP_ENV=production` 或 `prod`）采用 fail-closed 配置校验：要求 PostgreSQL/TLS 与显式 R2 配置；本地开发/测试继续保留 SQLite/本地文件默认行为。
- 保留 `GET /health` 作为进程存活检查，新增 `GET /ready` 检查数据库和对象存储依赖；R2 使用 HeadBucket 探测，响应只暴露安全状态，不返回凭证或 provider 原始异常。
- 新增 `docs/PRODUCTION_STORAGE_PREFLIGHT_D7A.md` 和相关自动化测试。
- Web 进程不要求持有独立备份目标凭证或备份加密密钥。

### CI 验证
- GitHub Actions [Run #200](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/46838495484)：结论 success。
- 合并前已核实 PR head SHA 与 CI 对应提交一致；Squash merge 成功。

### 边界与风险
- 未创建 Neon、Cloudflare R2 或独立备份资源；未连接真实 Neon/R2。
- 未读取、导出或迁移生产数据；未修改 Render 环境变量或部署设置；未部署。
- D7a 仅完成代码级配置预检与依赖就绪检查，不代表生产资源配置或线上验收完成。

### 下一步
- D7a 已完成。下一阶段 D7b：生产迁移预检、源数据清单、迁移前完整性检查与可审计报告；继续只做代码/文档/CI，不访问或迁移真实生产数据。


## 2026-12-02 — D7b 生产迁移只读预检（开发中）

### 当前进度
- 已按用户确认创建独立分支 `feat/storage-migration-preflight-d7b`。
- 新增 `backend/app/storage/migration_preflight.py`：只读检查数据库连通性、SQLite integrity_check、D3迁移涉及的表记录数、文档与Chunk数量、Embedding状态及本地原始文件存在性/大小/SHA-256。
- 报告区分 inventory complete 与 ready_for_migration；缺失文件、大小不匹配、数据库/必需表检查失败会阻止迁移就绪，缺少Chunk/Embedding作为需人工复核的warning。
- 新增自动化测试 `backend/tests/test_migration_preflight.py` 和操作说明 `docs/MIGRATION_PREFLIGHT_D7B.md`。
- CLI只写入操作者指定的JSON/Markdown报告文件；不执行数据库导出/导入，不访问R2，不修改数据库、文件、Manifest或环境配置。
- 已更新 Roadmap，记录 D7b 独立分支开发状态。

### 当前验证状态
- 尚未完成GitHub Actions CI验证，PR尚未创建。
- 需重点验证 SQLite integrity_check、PostgreSQL连接兼容、缺失文件/大小不匹配阻断、Embedding/Chunk警告以及报告脱敏。

### 安全与操作边界
- 仅计划在本地测试数据库、临时文件夹和CI PostgreSQL服务中验证。
- 不读取Render真实生产数据，不连接Neon或Cloudflare R2，不创建云资源或付费服务。
- 不修改Render环境变量、线上配置或部署；不执行任何生产数据迁移。
- 生产报告可能包含文档ID、文件名和SHA-256，真实报告应保存在访问受控位置，不提交到Git仓库。

### 下一步
- 完成代码审查和CI；全绿后创建PR供用户检查，未经用户确认不合并。


## 2026-12-02 — D7b 生产迁移只读预检合并完成（PR #40）

### 交付内容
- PR #40：[feat(storage): add read-only migration preflight (D7b)](https://github.com/dannisikong/enterprise-knowledge-agent/pull/40)，用户确认已合并至 `main`。
- 分支：`feat/storage-migration-preflight-d7b`；最终 Head SHA：`4f228ea6c98d558e9fbf70dc109f7dcd993935a9`。
- Merge commit：`2e4a3ffd84bf31cbd93830ec86221ba7d1b65277`。
- 新增 `backend/app/storage/migration_preflight.py`：只读检查数据库连通性、SQLite integrity_check、迁移相关表记录数、文档/Chunk/Embedding 状态、本地原始文件存在性、路径安全、文件大小和流式 SHA-256。
- 识别孤儿 Chunk；缺少必需表、表不可读、孤儿 Chunk、源文件缺失/大小不匹配等情况会阻止迁移就绪。可选表缺失及需人工复核的 Chunk/Embedding 情况作为 warning。
- PostgreSQL 查询使用 savepoint 隔离单条只读检查失败，避免一次查询错误使整个事务进入 aborted 状态。
- 生成 JSON 与 Markdown 报告，区分 `complete`、`ready_for_migration`、blockers 和 warnings；CLI 在盘点不完整或存在 blocker 时以非零退出。
- 新增 `backend/tests/test_migration_preflight.py`、PostgreSQL savepoint 集成测试及 `docs/MIGRATION_PREFLIGHT_D7B.md`。

### 合并与验证状态
- 用户于 2026-12-02 确认 PR #40 已合并。
- 最终 PR Head SHA 为 `4f228ea6c98d558e9fbf70dc109f7dcd993935a9`，Merge commit 为 `2e4a3ffd84bf31cbd93830ec86221ba7d1b65277`。
- 本次档案更新时尚未独立核实最终 Head SHA 对应的 GitHub Actions 全部检查结果，因此不在此记录 CI 全绿；应以 PR Checks / 对应 workflow run 为准。

### 安全与操作边界
- 预检工具只读，不执行数据库导出/导入，不访问 R2，不修改数据库、源文件或 Manifest。
- 未读取 Render 真实生产数据，未连接 Neon 或 Cloudflare R2，未创建云资源或付费服务。
- 未修改 Render 环境变量、线上配置或部署；未执行生产迁移。
- 真实预检报告可能包含文档标识、文件名和文件 SHA-256，应保存在访问受控的位置，不提交到仓库。

### 阶段结论与下一步
- D7b 代码已合并；D7c（生产切换步骤、回滚方案和故障手册）待开始。
- D7b 合并不代表生产预检已执行，也不代表可以开始生产迁移。连接真实 Neon/R2、读取/迁移生产数据、修改 Render 配置和部署仍需分别取得用户明确授权。


## 2026-12-02 — D7c 生产存储切换 Runbook（开发中）

### 当前进度
- 已按用户确认创建独立分支 `feat/storage-cutover-runbook-d7c`。
- 新增 `docs/STORAGE_CUTOVER_RUNBOOK_D7C.md`，覆盖切换前置条件、写入冻结与一致性快照、迁移顺序、数据库/对象对账、配置切换、验收、Go/No-Go、回滚决策、故障矩阵及旧存储保留规则。
- 特别明确：切换后新系统一旦接受写入，旧 SQLite 快照不再是无损回滚目标；当前项目尚无经过验证的 PostgreSQL/R2 → SQLite/本地存储反向同步能力，不能承诺直接切回旧存储无损。
- PR #41 尚待创建/CI 验证；本次仅提交操作手册，不改业务代码。

### 安全与操作边界
- 未创建 Neon、Cloudflare R2 或独立备份资源。
- 未连接真实生产数据库或对象存储；未读取、导出、迁移或删除 Render 生产数据。
- 未执行生产备份或恢复；未修改 Render 环境变量、线上配置或部署。
- 本手册不自动启用维护模式、切换流量或执行回滚；所有生产操作仍需单独明确授权。

### 下一步
- 完成文档自检并创建 PR #41；CI/检查结果以 GitHub PR Checks 为准。用户验收并明确确认合并前，不合并 PR。


## 2026-12-02 — D7c 生产存储切换 Runbook 合并完成（PR #41）

### 交付内容
- PR #41：[`docs(storage): add D7c production cutover runbook`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/41)，已 Squash merge 至 `main`。
- Merge commit：`01c4b227dba2bbb723ce1704be4ed67d48f30ff1`。
- 新增 `docs/STORAGE_CUTOVER_RUNBOOK_D7C.md`，涵盖切换前置条件、维护窗口与一致性快照、数据库/文件迁移顺序、完整性对账、配置切换、Go/No-Go、线上验收、故障矩阵、回滚决策树和旧存储保留规则。
- 明确切换后新系统一旦接受写入，旧 SQLite 快照不再是无损回滚目标；当前尚无经过验证的 PostgreSQL/R2 → SQLite/本地存储反向同步能力，禁止仅切回环境变量并声称无损回滚。

### CI 与边界
- GitHub Actions Run #215 / ID `46866283808`：Backend tests、Alembic migrations、PostgreSQL 16 integration tests、Frontend tests、typecheck/build 全部 success。
- 用户确认 PR #41 合并；Squash merge 成功。
- 本次仅合并操作手册与档案更新；未创建 Neon/R2/独立备份资源，未连接真实生产服务，未读取/导出/迁移生产数据，未修改 Render 环境变量或部署。

### 下一步
- D7c Runbook 已完成代码/文档合并。
- D7d：线上验收清单、自动化冒烟测试和演练报告，开始前先提交详细方案与分支/PR计划，等待用户确认。
- 真实云资源创建、生产预检/备份/迁移、Render 配置变更和部署仍需分别取得明确授权。


## 2026-12-02 — D7d 存储切换验收与演练报告（开发中）

### 当前进度
- 已创建独立分支 `feat/storage-cutover-acceptance-d7d`。
- 新增存储切换验收清单 `docs/STORAGE_CUTOVER_ACCEPTANCE_D7D.md`，明确切换前 Go/No-Go、切换后只读冒烟检查、写入验收需单独授权及失败处理。
- 新增演练报告模板 `docs/STORAGE_CUTOVER_DRILL_D7D.md`。
- 新增演练报告生成模块，输出 JSON/Markdown，记录 run_id、commit SHA、环境、时间、检查结果、passed/failed/skipped、blockers 和 overall_status。
- 新增 Fake R2 对象生命周期测试，覆盖 bucket access、put/get/exists/list/delete；复用既有生产配置、/ready 和 PostgreSQL 16 集成测试。
- CI 新增独立演练报告 job，汇总后端测试、PostgreSQL 集成和前端检查结果，并上传保留 14 天的 Artifact。

### 验证状态
- 当前分支代码尚未通过 GitHub Actions 验证；PR 尚未创建。
- 本地/CI 使用 fake R2 与临时 PostgreSQL，不连接真实 Neon/R2。
- 待 CI 核实报告生成、上传步骤以及所有测试结果。

### 安全边界
- 未创建 Neon/R2/B2 等资源。
- 未读取 Render 生产数据库或文件。
- 未执行生产数据迁移、生产备份或线上冒烟测试。
- 未修改 Render 环境变量、线上配置或部署。
- 不自动执行生产写入、上传或删除测试。


## 2026-12-02 — D7d 存储切换验收与演练报告合并完成（PR #42）

### 交付内容
- PR #42：[`feat(storage): add D7d cutover acceptance and drill reporting`](https://github.com/dannisikong/enterprise-knowledge-agent/pull/42)，已合并至 `main`。
- Merge commit：`f21e7b32b0cbd933873a4faba312f18795245bc4`。
- 新增 `docs/STORAGE_CUTOVER_ACCEPTANCE_D7D.md`：生产切换前 Go/No-Go、切换后只读冒烟验收、生产写入单独授权、失败处理与报告归档。
- 新增 `docs/STORAGE_CUTOVER_DRILL_D7D.md`：演练报告模板。
- 新增 JSON/Markdown 演练报告生成器，记录 run_id、commit SHA、环境、开始/完成时间、检查结果、passed/failed/skipped、blockers 和 overall_status。
- 新增 Fake R2 生命周期测试，覆盖 Bucket 访问检查、对象 put/get/exists/list/delete。
- CI 新增演练报告 Job，汇总后端测试、PostgreSQL 16 集成和前端检查结果，并上传保留 14 天的 Artifact。
- Roadmap 已更新：D7d 标记为已完成（代码/文档已合并）。

### 验证状态
- PR #42 已合并；Merge commit 已核实。
- 本次档案更新时未取得可核实的 GitHub Actions Run 结果，因此不记录 CI 全绿；请以 PR #42 的 Checks 页面为准。
- 自动演练报告属于 CI 环境报告，不代表真实 Neon/R2、生产迁移或线上切换已验证。

### 安全与操作边界
- 未创建 Neon/R2/B2 等云资源。
- 未读取 Render 生产数据库或原始文件。
- 未执行生产数据迁移、生产备份、线上只读/写入冒烟或恢复演练。
- 未修改 Render 环境变量、线上配置或部署。
- 生产写入验收仍需单独明确授权；生产资源创建、数据读取/迁移、配置变更和部署也分别需要授权。

### 阶段结论与下一步
- D1–D7d 的代码/文档阶段均已合并。
- D阶段真实生产落地仍未完成：需另行安排云资源创建与权限配置、生产只读预检、备份/恢复验证、数据迁移、对账和切换验收。任何生产操作均须先提交方案并取得对应授权。


## 2026-12-02 — D8a 生产资源准备与安全预检合并完成（PR #43）

### 交付内容
- PR #43：[D8a: production resource setup and security preflight](https://github.com/dannisikong/enterprise-knowledge-agent/pull/43)，已 Squash merge 至 `main`。
- 分支：`feat/production-resource-readiness-d8a`；最终 Head SHA：`62ca7e4bcab1ce3154976b41e521e4b1a1c83bda`。
- Merge commit：`971af158cb53263f24f9f7ac879f896437251055`。
- 新增 `docs/PRODUCTION_RESOURCE_SETUP_D8A.md`：明确 Neon PostgreSQL、私有 Cloudflare R2、独立 S3-compatible 加密备份目标的资源拓扑、资源配置清单、最小权限、环境变量用途及密钥恢复要求。
- 新增 `backend/app/storage/resource_preflight.py`：离线只读检查 PostgreSQL URL/TLS、R2 endpoint/凭证变量、对象前缀、Base64 32-byte 备份密钥和独立备份目标配置；报告只包含检查ID、安全说明和缺失变量名，不输出连接 URL、主机名、bucket 名称、用户名、凭证或密钥。
- 预检明确标注 scope 为 configuration-shape-only，不发起网络请求，不创建/修改/删除任何资源或对象。检查不能证明资源真实存在、权限有效或备份可恢复。
- 新增 `backend/tests/test_resource_preflight.py`，覆盖配置有效/缺失、PostgreSQL TLS、SQLite 拒绝、备份目标供应商隔离、HTTPS endpoint、路径前缀和敏感信息脱敏。

### CI 与合并
- GitHub Actions [Run #226](https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/46874899822)，最终 conclusion 为 success。
- Backend tests、PostgreSQL Alembic migration、PostgreSQL 16 integration、Frontend tests、typecheck/build 全部成功。
- 用户确认后 Squash merge；merge commit `971af158cb53263f24f9f7ac879f896437251055`。

### 安全与操作边界
- 未创建 Neon、Cloudflare R2 或独立备份云资源；未连接真实 provider。
- 未读取、导出或迁移 Render 生产数据库/文件；未执行生产备份或恢复。
- 未生成或配置任何生产凭证/加密密钥；未修改 Render 环境变量、线上配置或部署。
- D8a 只完成代码级配置形态预检和资源设置说明，不能替代真实云资源连通性、权限、备份和恢复验证。

### 下一步
- D8a 已完成。下一阶段 D8b：真实 Neon/R2/独立备份资源的创建与权限配置方案，先给出逐项操作步骤、成本/免费额度风险和凭证管理方式；未取得对应明确授权前，不创建资源、不生成密钥、不修改 Render。


## 2026-12-03 — D8b-1 免费额度资源方案合并完成（PR #44）

### 交付内容
- PR #44: https://github.com/dannisikong/enterprise-knowledge-agent/pull/44，用户确认已合并至 main。
- 分支：feat/free-tier-resource-plan-d8b；PR Head SHA：70ad314604e40830d41d9ba3bfd094f8e8f72644。
- 新增 docs/FREE_TIER_RESOURCE_SETUP_D8B.md：规定 Neon Free、Cloudflare R2 Standard 免费额度、无付费自动升级/扩容、本地加密备份、费用边界和安全检查。
- 更新 docs/PROJECT_ROADMAP.md：将零新增订阅费用设为当前求职 Demo 的硬约束。
- 更新 docs/PRODUCTION_RESOURCE_SETUP_D8A.md：明确 D8a 原独立云备份目标属于生产级设计，不是当前免费 Demo 的必需资源。

### 方案决策
- 仅使用 Neon Free + Cloudflare R2 免费额度；不创建 Backblaze B2 或其他付费独立备份服务。
- 使用既有加密备份能力生成本地备份文件，由用户手动下载/保存；密钥与备份文件分开保管。
- 免费额度不足时暂停相关上传/写入或回退本地演示；禁止自动升级、付费扩容或默默产生费用。
- 本地备份不等于自动异地灾备；当前 Demo 不承诺生产级 RPO/RTO。

### 安全边界
- PR #44 仅为文档与路线图调整；未创建 Neon/R2/B2 资源，未生成或配置凭证。
- 未连接真实 provider，未读取/导出/迁移 Render 生产数据，未修改 Render 环境变量或部署。
- D8a 的原生产级配置预检仍要求独立备份目标；D8c 前需增加单独的 free-demo 预检路径，不能用虚假凭证绕过旧预检。

### 下一步
- D8b-1 已完成。D8b-2：在用户另行授权后，由用户创建 Neon Free 与 R2 免费资源，再进行逐项只读配置/权限核验；若供应商要求付款方式或存在不可控超额费用风险，停止并先确认。
- 后续连接真实资源、配置 Render 凭证、生产数据迁移、部署和生产写入仍分别需要明确授权。


## 2026-12-04 — 2.2.1/2.2.2 答案质量标注集与评分规范合并完成（PR #45）

### 交付内容
- PR #45：https://github.com/dannisikong/enterprise-knowledge-agent/pull/45，已合并至 `main`。
- 分支：`feat/answer-quality-evaluation-22`。
- Merge commit：`3ab81c556fb33283f77f8ed9e7004d14a6cd7f8d`。
- 新增 `backend/evaluation/b2/answer_quality_dataset_b2.json`：为原有 40 道 B2 问题补充参考答案、原子必需事实、无答案约束和拒答预期。
- 新增 `docs/ANSWER_QUALITY_EVALUATION_22.md`：定义 Answer Correctness、Faithfulness、Citation Precision、Citation Coverage、Abstention Accuracy、Multi-document Completeness 六项 0–1 评分规范，并区分确定性自动检查与人工语义判断。
- 新增 `backend/evaluation/b2/validate_answer_quality_dataset.py`：结构校验脚本。
- 更新 `docs/PROJECT_ROADMAP.md`：2.2.1 与 2.2.2 标记完成；2.2.3–2.2.5 保持待办。

### 已完成核验
- 40 道问题、40 个唯一 ID；原始类别、问题文本、answerable 标记、证据锚点和预期来源文档均保留。
- 六份 fixture 文档已核对；所有原始证据短语均存在于指定文档。
- 本次核验为只读数据一致性检查；未调用模型或外部 Provider。

### 范围与边界
- PR #45 只完成评估标注集和评分规范；没有实现评估执行器，也没有运行答案生成/评分实验。
- 未修改检索或生成算法；未修改 Render 配置、未部署。
- CI 最终状态未在本次合并后独立核实，不记录为全绿；以 PR Checks 页面为准。
- 模型调用与可能产生的 API 费用，须在后续运行评估前单独确认。

### 下一步
- 进入 2.2.3：实现可重复执行的答案质量评估器，优先支持离线/人工标注结果录入和确定性检查；如需模型评审，必须单独设计费用控制、模型版本记录与人工复核。


## 2026-12-04 — 阶段 2.2.3 答案质量评估器开发中

- 分支：`feat/answer-quality-evaluator-223`，从当时 main HEAD `48c2ab957a78857764a1127c1fe1b09d3472536b` 创建。
- 新增离线评估执行器、人工评分结果示例和单元测试；支持部分题目录入、六项指标统计、类别统计、可追溯逐题结果、JSON/Markdown 报告。
- 确定性诊断仅检查空答案、引用结构、引用来源文档身份与预期来源集合；不将来源匹配误当作语义蕴含证明。
- 无答案题的非空答案只提示人工复核，不自动判错；未评分/不适用分数以 null 表示并从均值分母排除。
- 不调用 LLM 或外部 Provider，不修改检索/生成逻辑，不修改 Render 配置、不部署。
- 本次记录为开发中；测试与 CI 结果待 PR Checks 验证，合并后再更新主分支档案。


## 2026-12-04 — 阶段 2.2.3 答案质量评估器合并完成（PR #46）

### 交付内容
- PR #46: https://github.com/dannisikong/enterprise-knowledge-agent/pull/46，已合并至 `main`。
- 分支：`feat/answer-quality-evaluator-223`。
- Merge commit：`91e39e0acc35a7856654135537f634b3a26976ba`。
- 新增 `backend/evaluation/b2/answer_quality_evaluator.py`：加载并校验人工评审结果，计算六项指标的总体/分类均值，区分已评分与未评分项，生成 JSON/Markdown 报告，并输出逐题诊断。
- 新增 `backend/evaluation/b2/answer_quality_results.example.json`：人工评审结果录入模板。
- 新增 `backend/evaluation/b2/tests/test_answer_quality_evaluator.py`：覆盖数据集唯一性、部分结果、未知/重复题目、非法分数、重复引用 ID、来源不匹配、拒答题人工复核提示及报告输出。
- 更新 `docs/ANSWER_QUALITY_EVALUATION_22.md`：补充输入格式、运行命令、确定性诊断边界和解释约束。
- 更新 Roadmap：2.2.3 标记完成；2.2.4 本地样例验证、2.2.5 正式评估运行仍待完成。

### 验证状态
- 合并已通过 GitHub PR 状态核实；merge commit 为 `91e39e0acc35a7856654135537f634b3a26976ba`。
- 合并后 Actions run #47285332886：Frontend typecheck/build 已 success；Backend tests 在本次核验时仍为 in_progress，因此暂不记录 CI 全绿。后续以该 run 最终结果为准。
- 评估器不调用 LLM/外部 Provider。输入中 null 分数不参与均值；部分提交会列出缺失题目。
- 确定性检查只核对结构与来源文档身份，不证明引用片段语义上支持答案；拒答题非空答案只提示人工复核，不自动判错。

### 操作边界
- 未修改检索或答案生成算法。
- 未修改 Render 环境变量、线上配置或部署。
- 未运行真实答案质量评估，也未产生模型 API 调用费用。

### 下一步
- 2.2.4：确认 Backend CI 最终状态，并用样例输入执行本地端到端验证。
- 2.2.5：使用真实系统回答进行人工评分和报告分析；任何模型辅助评审或外部模型调用须先单独确认成本与方式。


## 2026-12-06 — 阶段 2.2.4 答案质量评估器自动化验证合并完成（PR #47）

### 交付内容
- PR #47：https://github.com/dannisikong/enterprise-knowledge-agent/pull/47，已合并至 `main`。
- 分支：`verify/answer-quality-evaluator-224`；最终 Head SHA：`af8f7dee9c4feee8612db6743e19cbc3d29adc44`。
- Merge commit：`b92ab0ef402489834ab38159e2d4a7c6c9083ef9`。
- 在 `backend/evaluation/b2/tests/test_answer_quality_evaluator.py` 补充空评分提交和端到端报告生成测试。
- 空评分场景验证各指标均值为 null、已评分/未评分计数为 0、提交覆盖率为 0、缺失题目数为 40，且不会发生除零错误。
- 端到端测试调用评估器生成 JSON 与 Markdown 报告，验证 JSON 可解析、run_id、覆盖率、指标统计和 Markdown 报告内容；从 Markdown 缺失 ID 列表中解析并校验缺失题目，而不是依赖固定顺序。

### CI 验证
- GitHub Actions Run #47613907739：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47613907739，最终所有 Job 均 success。
- Backend tests：成功；包括后端单元测试、PostgreSQL Alembic migration 和 PostgreSQL 16 integration tests。
- Frontend typecheck and build：成功；包含前端测试与构建。
- Storage cutover drill report：成功；报告生成与 Artifact 上传成功。

### 操作边界
- 本次只增加自动化测试，没有调用 LLM 或外部 Provider，不产生模型 API 调用费用。
- 未修改检索/答案生成算法，未修改 Render 环境变量、线上配置或部署。
- 该 CI 端到端测试使用测试样例，不等于已对线上真实回答完成答案质量评分。

### 下一步
- 进入 2.2.5：从真实系统 Trace 中选取 B2 对应问题的回答，按六项评分规范进行人工评分，运行评估器生成质量报告并分析失败类别。
- 任何模型辅助评审或外部模型调用，须先单独确认模型、费用和运行方式；优先使用离线人工评分，保持免费 Demo 约束。


## 2026-12-06 — 免费 Demo 存储架构决策与 A1 合并（PR #48）

### 架构决策
- 用户明确表示无法承担 Cloudflare 费用，求职 Demo 采用方案 A：不依赖 Cloudflare R2 或 Neon PostgreSQL，默认使用 Render Free 本地 SQLite + LocalObjectStorage，接受临时文件系统可能丢失数据。
- PostgreSQL、R2、迁移和备份/恢复实现保留为可选扩展能力，不作为当前 Demo 的运行前提。
- 不创建付费资源，不配置 Cloudflare R2/Neon，不修改 Render 环境变量，不迁移生产数据，不部署。
- Render Free 本地 SQLite、上传文件、Trace、会话等可能因重启、重新部署或实例替换而丢失；本地加密备份是手动操作，不是自动异地灾备。
- 模型/Embedding/Reranker API 可能单独产生调用费用，存储零费用不代表第三方模型调用免费。

### A1 交付
- PR #48：[A1: define zero-cost demo storage profile](https://github.com/dannisikong/enterprise-knowledge-agent/pull/48)，已合并至 main。
- 分支：`chore/free-demo-storage-profile-a1`。
- Merge commit：`3e34662383d2fac38c8f7b0a53aba250a113264b`。
- `backend/.env.example` 示例配置更新为 `APP_ENV=demo`、`STORAGE_BACKEND=local`；不设置 `DATABASE_URL` 时使用 SQLite。
- 新增 `docs/FREE_DEMO_STORAGE_PROFILE_A1.md`，记录架构选择、临时存储限制、成本边界和后续阶段。
- A1 只改环境模板与文档，没有改运行时逻辑、创建云资源、修改 Render 配置或部署。

### CI 状态
- GitHub Actions run #47644060680。
- GitHub Actions run #47644060680：Backend tests、Frontend typecheck/build、Storage cutover drill report 全部 `success`。

### 下一步
- A2：增加明确的 Demo 运行时保护，确认 `APP_ENV=demo` 下 SQLite + LocalObjectStorage 的选择和预检行为；保留 production fail-closed 安全边界。
- A2 开发前先给出具体实现方案并等待用户确认；每个阶段仍独立分支/PR，CI 通过后由用户决定是否合并。
- 不部署、不修改 Render 环境变量，除非用户另行明确授权。

## 2026-12-07 — A2 免费 Demo 运行时保护合并完成（PR #49）

### 交付内容
- PR #49：[A2: add zero-cloud demo runtime safeguards](https://github.com/dannisikong/enterprise-knowledge-agent/pull/49)，用户已确认合并至 `main`。
- 分支：`feat/demo-runtime-safeguards-a2`；PR Head SHA：`f62ec6cbd438580f360c91503a2f445ec18eb311`。
- 在 `backend/app/storage/production_preflight.py` 中增加 `APP_ENV=demo` 专属配置验证：Demo 模式拒绝非空 `DATABASE_URL`，并要求 `STORAGE_BACKEND=local` 或省略；避免误连 Neon/R2。
- production/prod 模式继续保留 PostgreSQL/TLS + R2 fail-closed 检查；dev/test 模式保持既有行为。
- 增加 runtime readiness 检查辅助逻辑，安全返回 database/object storage 检查状态。
- 新增/更新测试覆盖 Demo 默认 SQLite + LocalObjectStorage、拒绝 DATABASE_URL/R2 选择器及存储后端默认值。
- 新增 `docs/DEMO_RUNTIME_A2.md`，并更新免费 Demo 存储说明。

### CI 验证
- GitHub Actions Run #47645365491：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47645365491，最终状态 `completed / success`。
- Backend tests：success，包含 Alembic PostgreSQL migration 与 PostgreSQL 16 integration tests。
- Frontend typecheck and build：success，包含前端测试与构建。
- Storage cutover drill report：success，报告生成与 Artifact 上传成功。

### 操作边界
- 未创建或访问 Neon、Cloudflare R2 等云资源。
- 未修改 Render 环境变量或线上配置；未迁移生产数据；未部署。
- 本次为代码与文档合并，不代表 Render 线上已启用 `APP_ENV=demo`，也不代表线上运行状态已验证。

### 下一步
- A1、A2 已完成；下一阶段 A3：将六份演示样例文档纳入版本控制，并设计安全、幂等的初始化/恢复流程，不能覆盖用户数据。
- A3 开发前先提交具体实现方案与独立分支/PR计划，等待用户确认。


## 2026-12-07 — A3 演示样例文档初始化与恢复合并完成（PR #50）

### 交付内容
- PR #50：https://github.com/dannisikong/enterprise-knowledge-agent/pull/50，用户确认已合并至 `main`。
- 分支：`feat/demo-corpus-seed-a3`；PR Head SHA：`5459d562021c6e32fc1920f54dcebb295f2f9d72`。
- Merge commit：`dfc5c862f8ad2734bac3ca9ef4c65eca69285abc`。
- 新增 `backend/app/services/demo_corpus_service.py`：使用六份受版本控制的 B2 Markdown fixture，按 Session 和稳定 fixture key 初始化/恢复；重复执行幂等。
- 新增 `POST /demo/corpus/initialize`，要求当前 Session 认证；前端增加显式初始化/恢复按钮和 Render Free 临时存储风险提示。
- 不通过文件名识别样例，不覆盖用户上传的同名文件；不同 Session 的样例彼此隔离。
- 删除样例后可由用户显式触发恢复；缺失本地对象、文档记录或 chunks 时按设计补齐。
- 初始化/恢复不调用 Embedding、LLM、Reranker 或其他外部 Provider；新建/重建 chunks 标记为 embedding pending，关键词检索仍可使用。
- 新增测试覆盖首次导入、幂等、Session 隔离、同名用户文件保护、删除后恢复、本地对象缺失恢复和不调用 Embedding provider；新增 `docs/DEMO_CORPUS_A3.md`。

### CI 验证
- GitHub Actions Run #47749471233：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47749471233，最终 `completed / success`。
- Backend tests：success。
- Frontend typecheck and build：success。
- Storage cutover drill report：success。

### 操作边界
- 未创建云资源，未调用外部模型 API。
- 未读取/导出/迁移生产数据，未修改 Render 环境变量或线上配置，未部署。
- A3 只能从仓库恢复六份演示样例；若 SQLite 与 Session 同时丢失，需要新建 Session 重新初始化，不能恢复旧会话、聊天历史、用户上传文件或 Trace。

### 下一步
- A3 已完成代码合并与 CI 验证，尚未部署。
- 下一阶段 A4：检测 SQLite/本地源文件缺失，向用户/管理员提供明确状态和恢复提示。先提交实施方案与独立分支/PR计划，等待用户确认后再开发。


## 2026-12-07 — A4 后端存储状态检测合并完成（PR #51）

### 交付内容
- PR #51：https://github.com/dannisikong/enterprise-knowledge-agent/pull/51，用户确认已合并至 `main`。
- 分支：`feat/demo-storage-health-a4`；PR Head SHA：`ba1157693824e3ba1a8e1d6493c2b9f732449d8b`。
- Merge commit：`e5ff6837c1019c2728a2ab8e38aae88809e8eb81`。
- 新增 `backend/app/services/demo_storage_health_service.py` 和只读接口 `GET /demo/status`，按当前 Session 返回 SQLite、本地对象存储、六份演示样例和 Embedding 状态。
- 检查样例源对象缺失但不自动恢复；不创建目录/数据库、不做全量文件扫描、不触发 Embedding/LLM/其他外部 Provider。
- 响应明确说明 Render Free 本地存储为临时存储，以及样例可恢复、用户上传文件/旧 Session/聊天历史/Trace 不保证可恢复等边界。
- 新增 `backend/tests/test_demo_storage_health.py`，覆盖样例未初始化、初始化后 embedding pending、源对象缺失、SQLite 缺失且不自动创建等场景。

### CI 验证
- GitHub Actions Run #47752909699：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47752909699，最终 `completed / success`。
- Backend tests：success。
- Frontend typecheck and build：success。
- Storage cutover drill report：success。

### 操作边界与下一步
- PR #51 只完成后端状态检测；A4 的前端状态展示仍待 PR #52。
- 未创建云资源、未调用模型 API、未读取/迁移生产数据、未修改 Render 环境变量或部署。
- 下一步在独立分支完成前端状态展示、异常说明和 H5 适配；A4整体完成后再进入 A5。

## 2026-12-07 — A4 免费 Demo 存储状态检测与前端展示合并完成（PR #51、#52）

### 交付内容
- PR #51：[A4 backend storage health check](https://github.com/dannisikong/enterprise-knowledge-agent/pull/51)，已合并；merge commit：`e5ff6837c1019c2728a2ab8e38aae88809e8eb81`。
- PR #51 新增只读接口 `GET /demo/status`，使用当前 Session 认证，检查 SQLite、本地对象存储、六份演示样例和 Embedding 索引状态；缺失样例源对象只报告，不自动恢复。
- PR #52：[A4 frontend storage health panel](https://github.com/dannisikong/enterprise-knowledge-agent/pull/52)，已由用户确认合并；分支：`feat/demo-storage-health-ui-a4`；Head SHA：`12180617588bb3ccd5e7904ee7b64f24968cf7fd`；Squash merge commit：`bf1cdf9af567f13639e1e1ea5d83adcf39e91014`。
- PR #52 在知识库管理区展示数据库、本地文件存储、演示样例和 Embedding 状态，显示样例/文档计数、用户上传/会话/向量索引恢复边界和 Render Free 临时存储警告；支持手动刷新，并适配 H5。
- 状态刷新为只读操作，不触发样例初始化、自动修复、重新索引或外部模型调用。

### CI 验证
- PR #52 GitHub Actions Run #47758003667：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47758003667，最终 `completed / success`。
- Backend tests：success，包含 PostgreSQL migration/integration 检查。
- Frontend typecheck and build：success，包含前端测试与构建。
- Storage cutover drill report：success。

### 操作边界与阶段结论
- A4 后端和前端两部分均已合并，A1–A4 代码阶段完成；A5（免费 Demo 手动备份/恢复可操作路径）和 A6（全量自动化测试、文档清理与 Demo 验收）仍待规划/实施。
- 未创建或访问 Neon、Cloudflare R2 等云资源；未调用外部模型 API；未读取/迁移生产数据。
- 未修改 Render 环境变量、线上配置或部署。代码合并与 CI 通过不代表线上已启用或验证。



## 2026-12-07 — A5a 免费 Demo 本地加密备份与隔离恢复合并完成（PR #53）

### 交付内容
- PR #53：https://github.com/dannisikong/enterprise-knowledge-agent/pull/53，用户确认合并至 `main`。
- 分支：`feat/demo-backup-core-a5a`；最终 Head SHA：`b3b06e167aec52df94d8fcb4e2a6f535671d6a07`。
- Squash merge commit：`6bcd2e764254427cbcc684c9fa6db2dec41054d8`。
- 新增 `backend/app/storage/demo_backup.py`，提供 `keygen`、`backup`、`restore` 三个 CLI 子命令。
- 备份使用 SQLite Backup API 创建一致性数据库快照，并对 LocalObjectStorage 全量对象归档；数据库与对象归档分别使用 AES-256-GCM 加密。
- Backup Manifest 记录组件状态、加密算法、密文大小、SHA-256 和非秘密 Key Reference；恢复前验证 Manifest、密文摘要与认证，恢复后验证 SQLite `PRAGMA quick_check` 和每个对象的大小/哈希。
- 恢复只写入全新隔离目录，不覆盖现有目录或在线数据；对象归档逐项校验成员路径，不使用不安全的批量解压。
- 新增 `backend/tests/test_demo_backup.py` 与 `docs/DEMO_BACKUP_A5A.md`，覆盖备份恢复往返、空对象目录、目标覆盖拒绝、错误密钥、密文篡改、损坏 Manifest、路径穿越、失败清理及 Demo 配置约束。

### CI 验证
- GitHub Actions Run #47768021211：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47768021211，最终 `completed / success`。
- Backend tests：270 passed / 6 skipped。
- PostgreSQL Alembic migration 与 PostgreSQL 16 integration tests：success。
- Frontend typecheck and build：success。
- Storage cutover drill report：success。

### 使用约束与操作边界
- CLI 仅支持 `APP_ENV=demo` + SQLite + LocalObjectStorage，拒绝设置 `DATABASE_URL` 或选择 R2。
- 执行备份前必须停止应用及其他可能写入数据库/对象文件的进程；SQLite Backup API 保证数据库快照一致性，但数据库和对象文件之间的一致性依赖同一维护窗口。
- 备份密钥由用户本地生成并独立保管，不得提交到仓库或与备份文件放在一起；丢失密钥无法恢复。
- 备份包含完整数据库与上传对象，属于敏感数据。Render Free 临时文件系统不能作为唯一备份副本。
- 恢复只用于新目录的隔离验证，不会自动替换线上数据；线上覆盖恢复需另行设计和授权。
- 本次未创建 Neon/R2 或其他云资源，未调用模型 API，未读取/迁移生产数据，未修改 Render 环境变量、线上配置或部署。
- A5a 仅完成本地备份/恢复核心；管理员认证备份下载入口（A5b）仍待开发与单独确认。

### 下一步
- A5a 已完成并合并。下一步为 A5b：管理员认证保护的手动备份下载接口及后台状态展示。需先提交实施方案/PR 计划并取得用户确认；不得自动开始。


## 2026-12-07 — A5b 管理员安全备份下载合并完成（PR #54）

### 交付内容
- PR #54：[A5b: add secure administrator Demo backup download](https://github.com/dannisikong/enterprise-knowledge-agent/pull/54)，已由用户确认并 squash merge 至 `main`。
- 分支：`feat/demo-backup-download-a5b`；最终 Head SHA：`75aa5a0c69b394bf127ef9883655ec203bc73af5`。
- Squash merge commit：`531a943f4fe0fb8b38a043086a2961730f9307ba`。
- 管理后台新增手动加密备份入口和下载接口，复用 A5a SQLite + LocalObjectStorage AES-256-GCM 备份能力；生成 ZIP 包，包含 Manifest、加密数据库和加密对象归档。
- 备份仅允许 `APP_ENV=demo`、SQLite（不设置 `DATABASE_URL`）、`STORAGE_BACKEND=local` 和有效的 Base64 32-byte `BACKUP_ENCRYPTION_KEY`。
- 新增跨进程本地文件锁屏障：普通 HTTP 请求持共享锁至 ASGI 响应结束；备份创建维护标记并获取独占锁，等待在途请求结束。备份窗口内普通请求（含读取）返回可重试 HTTP 503；等待超过 30 秒则拒绝备份。
- 下载使用短时一次性随机凭证，仅放在 HttpOnly Cookie，不进入 URL 或 JavaScript；下载流式传输，结束后清理临时文件。管理员后台新增“加密备份”操作面板和安全/限制说明。
- 新增后端测试、前端组件测试及 `docs/DEMO_BACKUP_A5B.md`。

### CI 验证
- 最终 GitHub Actions Run #47774056190：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47774056190，`completed / success`。
- Backend：277 passed / 6 skipped。
- PostgreSQL Alembic migration 成功；PostgreSQL 16 integration：17 passed。
- Frontend：5 tests passed；typecheck 与 production build 成功。
- Storage cutover drill report：passed。
- 该最终 Run 对应 PR 合并前最终提交 `75aa5a0c69b394bf127ef9883655ec203bc73af5`。

### 安全与运行边界
- 本地锁仅协调共享同一台机器/数据卷的进程，不是跨主机分布式锁；未来如使用多实例或独立文件系统，必须重新设计协调机制。
- 快照窗口会短暂阻断所有普通 HTTP 请求（读请求也包括在内）；未来新增后台写任务也必须加入同一屏障。
- 备份临时 ZIP 存放于本地临时目录，10 分钟有效；Render Free 临时文件系统可能在重启/实例替换时丢失，用户必须将下载文件另存到独立设备/介质。
- 不包含自动定时备份、云备份或在线覆盖恢复；备份密钥必须由用户自行设置并独立保管，不通过聊天传递。
- 未创建 Neon/R2 或其他云资源，未调用 LLM/Embedding Provider，未读取/迁移生产数据，未修改 Render 环境变量、线上配置或部署。

### 阶段结论与下一步
- A5a（本地加密备份/隔离恢复 CLI）和 A5b（管理员安全下载）均已合并，A1–A5 代码阶段完成；均未部署或进行线上验收。
- 下一阶段 A6：规划全量自动化测试复核、文档清理和求职 Demo 验收。开始前仍需先给出范围/计划并取得用户确认。


## 2026-12-07 — A6a 自动化测试审计与覆盖缺口补齐合并完成（PR #55）

### 交付内容
- PR #55：[A6a: audit and strengthen automated test coverage](https://github.com/dannisikong/enterprise-knowledge-agent/pull/55)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6a-coverage-audit`；最终提交：`362f0f3ce2c9aa508baed595377526e6bc80bff6`。
- 新增 `backend/tests/test_admin_backup_failures.py`，覆盖备份快照生成失败后的临时目录清理、ZIP 打包失败后的临时目录清理，以及过期下载凭证拒绝和目录清理。
- 新增 `frontend/src/admin/BackupPanel.test.tsx`，覆盖备份 API 失败提示、不错误触发下载、生成期间防重复提交，以及成功后启动一次下载。
- 新增 `docs/A6A_TEST_COVERAGE_AUDIT.md`，梳理 Session 生命周期/隔离、上传解析、检索、Demo 运行时、加密备份和管理员备份 UI 的既有测试覆盖及已知限制。

### CI 验证
- PR 初始提交 Run #47785689223：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47785689223，全部 Job success。
- 审计文档更新后的最终提交 Run #47786012533：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47786012533，Backend tests、PostgreSQL Alembic migration、PostgreSQL 16 integration、Frontend Vitest/typecheck/build、Storage cutover drill report 全部 success。
- CI 通过不代表真实浏览器 E2E 或线上运行验收；前端本阶段仍使用 Vitest/Testing Library 组件测试。

### 操作边界与阶段结论
- 本 PR 未改运行时业务逻辑；测试使用临时本地数据与 mock，不调用真实 LLM、Embedding、Reranker 或付费 Provider。
- 未创建云资源、未读取/迁移生产数据、未修改 Render 环境变量/线上配置、未部署。
- A6a 测试审计与针对 A5b 备份失败路径的补测已完成并合并；未声称行覆盖率达到特定比例，也未声称穷尽所有 API/异常分支。
- 答案质量评估 2.2.5 仍需真实 Trace 和人工评分，不以合成数据代替。

### 下一步
- A6b：验证关键端到端业务流程（Session、文档上传/解析/分块/索引、检索、多轮问答、流式引用、Trace/反馈、Demo 状态、管理员备份下载）。优先复用现有 pytest/Vitest；只有确有必要时才引入免费浏览器测试方案。
- A6c：清理 README/架构说明，补齐系统数据流与安全/容错说明、5–8 分钟演示脚本和最终验收清单。
- A6b/A6c 均需分别创建分支与 PR，CI 通过后等待用户确认合并；不部署、不创建付费资源、不调用真实模型 API。


## 2026-12-07 — A6b-1 后端端到端流程测试合并完成（PR #56）

### 交付内容
- PR #56：https://github.com/dannisikong/enterprise-knowledge-agent/pull/56，已合并至 `main`。
- 分支：`test/a6b-backend-e2e`；Head SHA：`0f7337b00848b7271f0a2799332f8a369e7e94ad`。
- Merge commit：`e8b87e2d41e0a9aeaaa56aeba27ae478d7ea5c29`。
- 新增 `backend/tests/test_a6b_end_to_end.py` 两条 API 级端到端测试：
  - TXT 上传、文档列表、关键词检索、流式问答、持久化消息/引用、Trace 详情及反馈。
  - ZIP 批量导入、文档检索及跨 Session 隔离。
- 使用临时 SQLite、本地对象存储和 Mock LLM stream，不调用真实模型 API。

### CI 验证
- GitHub Actions Run #47792356431（Run #298）：所有 Job 最终 success。
- Backend tests、PostgreSQL Alembic migration、PostgreSQL 16 integration、Frontend tests/typecheck/build、Storage cutover drill report 均通过。

### 操作边界
- 仅增加测试；未修改业务运行逻辑。
- 未创建付费资源、未调用真实模型 API、未修改 Render 配置、未部署、未迁移生产数据。

### 下一步
- A6b-2：前后端关键交互验证。
- A6b-3：完整流程回归与测试报告。
- A6c：README、架构/数据流/安全说明、演示脚本及最终验收清单。
- 各阶段仍使用独立分支/PR，CI 通过后由用户确认合并。


## 2026-12-07 — A6b-2 前端关键交互自动化测试合并完成（PR #57）

### 交付内容
- PR #57：https://github.com/dannisikong/enterprise-knowledge-agent/pull/57，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6b-frontend-flow`；最终提交：`d535a6d3c123456a59b5b999241dba06d3aae609`。
- 新增 `frontend/src/App.flow.test.tsx`，覆盖：
  1. 文档上传成功、解析/分块提示及文档列表刷新。
  2. 上传失败提示、文件输入重置及重试入口。
  3. SSE 流式回答、引用标记展示及来源证据展开。
- 测试使用 mock API、内存 SSE 流和 jsdom，不访问真实后端、不调用真实 LLM/Embedding API、不使用付费测试服务。

### CI 验证
- GitHub Actions Run #47801919437（Run #304）：最终 `completed / success`。
- Backend tests：success。
- Frontend typecheck and build（含 Vitest）：success。
- Storage cutover drill report：success。
- 初始 CI 曾发现引用展开断言与当前 UI 交互不一致；已将断言修正为点击来源文档控件展开证据，最终提交的 CI 全部通过。

### 操作边界与下一步
- PR 仅新增前端自动化测试，没有修改运行时业务逻辑。
- 未创建付费资源、未调用真实模型 API、未修改 Render 配置、未部署、未迁移生产数据。
- A6b-2 已完成并合并。下一步 A6b-3：完整流程回归与测试报告；之后 A6c：README、架构/数据流/安全说明、演示脚本和最终验收清单。
- 答案质量评估 2.2.5 仍需真实 Trace 与人工评分，不以模拟数据替代。


## 2026-12-07 — A6b-3 完整流程回归报告合并完成（PR #58）

### 交付内容
- PR #58：[test: document A6b end-to-end regression coverage](https://github.com/dannisikong/enterprise-knowledge-agent/pull/58)，已于 2026-12-07 合并至 `main`。
- 分支：`test/a6b3-regression-report`；Head SHA：`53c939faf5f4b430ae39b3f76d8842ab125844ae`。
- Merge commit：`27c4d6822fd5072ae6bb6a21eab63d2c7941e6d9`。
- 新增 `docs/A6B_REGRESSION_REPORT.md`，汇总 A6b-1 后端 API 流程、A6b-2 前端上传/聊天交互，以及 A6a 管理员备份失败处理测试。
- 报告覆盖 TXT 上传、ZIP 批量导入、文档检索、流式问答、消息/引用持久化、Trace/反馈、Session 隔离、前端上传成功/失败、SSE 引用证据展开及备份失败路径。
- 由于现有 A6a/A6b 测试已覆盖本阶段约定的高价值链路，没有为增加测试数量而重复添加用例；本 PR 为测试覆盖盘点和边界说明文档。

### CI 验证
- GitHub Actions Run #47805249403：https://github.com/dannisikong/enterprise-knowledge-agent/actions/runs/47805249403，最终 `completed / success`。
- Backend tests：success。
- Frontend typecheck and build（含前端测试）：success。
- Storage cutover drill report：success。

### 覆盖边界与操作约束
- 前端自动化测试运行于 Vitest/jsdom + Testing Library，不等同于真实浏览器 E2E。
- 后端模型流使用 Mock；不代表真实 LLM/Embedding Provider 的可用性或答案质量。真实 Trace 答案质量评估 2.2.5 仍待真实 Trace 和人工评分。
- 未覆盖所有 SSE 网络中断/代理超时/浏览器取消场景；Render Free 临时文件系统仍不提供持久化保证。
- 本 PR 仅新增文档，没有修改运行时业务逻辑；未调用真实模型 API、未创建付费资源、未修改 Render 环境变量/线上配置、未部署、未迁移生产数据。

### 阶段结论与下一步
- A6b-1、A6b-2、A6b-3 均已合并，A6b 自动化回归阶段完成。
- 下一步 A6c：README 与架构文档清理、系统数据流/安全/容错说明、5–8 分钟演示脚本及最终验收清单。
- A6c 仍按独立分支/PR 推进，CI 通过后由用户确认合并；不部署、不创建付费资源、不调用真实模型 API。


## 2026-12-08 — A6c 工程文档与求职作品集收尾合并完成（PR #59）

### 交付内容
- PR #59：[docs: finish A6c portfolio documentation](https://github.com/dannisikong/enterprise-knowledge-agent/pull/59)，已合并至 `main`。
- 分支：`docs/a6c-portfolio-finish`；PR Head SHA：`e1eb071d120e5af8a8fd58f27d132b2e82d84f31`。
- Merge commit：`de09b9c74594676f14fed4435900a836be6dfd44`。
- README 对齐当前免费 Demo 配置，修正 Embedding 示例为 `text-embedding-v1`，补充本地运行/测试命令和 Render Free 临时存储风险。
- 新增 `docs/ARCHITECTURE.md`、`docs/SECURITY_AND_FAILURE_MODES.md`、`docs/DEMO_SCRIPT.md`、`docs/PORTFOLIO_ACCEPTANCE_CHECKLIST.md`。
- 更新 `docs/PROJECT_CONTEXT.md`，记录当前架构、项目边界、已完成事项和剩余限制。

### 合并核验与边界
- 已从 GitHub PR #59 核实 `merged=true`，合并时间：2026-12-08 02:28:49 UTC。
- PR 为纯文档整理；未修改运行时业务代码或 workflow。
- 未调用真实模型 API、未创建付费资源、未修改 Render 配置/环境变量、未部署、未迁移生产数据。
- PR 描述记录文档内容交叉核对和前端测试命令核实；本次不把文档合并等同于线上运行验收或真实模型质量验证。

### 阶段结论与剩余事项
- A6c 已完成并合并；A1–A6c 免费 Demo 工程收尾阶段完成。
- 后续仍有独立事项：线上部署/验收（需用户单独授权）；答案质量评估 2.2.5（需真实 Trace 与人工评分）；基于真实 Trace/反馈的 RAG 质量优化；SSE 中断/代理超时等剩余故障场景。
- Render Free 临时文件系统仍可能丢失 SQLite、上传文件、Session、聊天历史和 Trace；手动加密备份不等于自动异地备份。
