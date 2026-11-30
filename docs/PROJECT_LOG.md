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
- PR #22 已合并；下一步进入 C2 Dashboard。
- 合并后继续 C2 Dashboard。
