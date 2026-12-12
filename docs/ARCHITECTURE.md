# RePoDigest 架构设计

> 状态：v0.5。GitHub Search、规则过滤、topics 分类、SQLite/JSON 去重、可选 AI 摘要、loopback 排名表面板已实现。项目不包含 MCP、Webhook 或推送功能。

> 项目为非官方工具。本文不构成法律意见；许可证与合规判断见 [`compliance/LICENSE_DECISION.md`](compliance/LICENSE_DECISION.md)。

## 1. 目标与非目标

### 目标

1. 用**低频定时任务**发现 GitHub 开源项目，而不是实时抓取；
2. 类别、星标阈值、快照数量、AI 开关全部配置化；
3. 按 GitHub repository topics 分类，前台以 `#topic` 标签筛选；
4. 规则过滤在前，AI 摘要/精选在后，AI 不可用时降级；
5. 核心是 CLI + 版本化 JSON；`serve` 提供只绑定 loopback 的只读排名表面板；
6. 不内置、不分发、不运营任何网络通道或加速服务。

### 非目标

- 不提供 MCP / Agent API；
- 不提供 Webhook、邮件、推送或通知；
- 不做 GitHub 网页代理、镜像站、VPN、隧道；
- 不做实时搜索、全量镜像、批量转载 README；
- 不发布 wheel/Docker/二进制（当前分发形态）。

## 2. 系统上下文

```mermaid
flowchart LR
    CFG["config.yaml"] --> CLI["pipeline CLI"]
    CAT["categories.yaml"] --> CLI
    GH["GitHub Search API<br/>公开元数据"] <--> CLI
    CLI --> DB[("SQLite<br/>去重/状态")]
    CLI --> JSON["data/projects.json"]
    CLI -. "可选：最小字段" .-> AI["AI API<br/>OpenAI-compatible"]
    JSON --> SERVE["pipeline serve<br/>loopback HTTP"]
    SERVE --> WEB["排名表 / #topic 标签 / 全站搜索"]
    WEB <-->|"/api/search"| GH
```

关键点：

- GitHub API 是唯一发现源；不抓取 GitHub HTML；
- AI 是可选摘要增强，不是流水线前置条件；
- `serve` 只绑定 loopback，静态资源 + 本地 JSON + GitHub 全站搜索；
- 无 MCP、无 Webhook、无推送。

## 3. 模块与目录

| 路径 | 职责 |
|---|---|
| `pipeline/cli.py` | `validate-config` / `run` / `serve` 入口 |
| `pipeline/config.py` | YAML 加载、Schema 校验、类别解析 |
| `pipeline/runner.py` | 抓取、过滤、分类、AI、去重、JSON 编排 |
| `pipeline/github.py` | Search API、限流、退避、元数据解析 |
| `pipeline/classify.py` | 按 GitHub repository topics 分类，回落搜索类别 |
| `pipeline/filters.py` | 星标/时间/归档/fork/blocklist/规则评分 |
| `pipeline/store.py` | SQLite 去重、JSON 合并与原子写入 |
| `pipeline/ai.py` | 可选 AI 分类/摘要、Schema 校验、逐条降级 |
| `pipeline/serve.py` | loopback HTTP、`/api/projects`、`/api/search` |
| `pipeline/link_rewrite.py` | 纯展示链接改写，默认关闭 |
| `web/` | 排名表、topics 标签、搜索与设置（原生 HTML/CSS/JS） |
| `schemas/` | 配置/分类/AI 输入输出/项目输出 Schema |
| `data/` | 生成的 JSON 与 SQLite；示例快照 |

## 4. 数据流

1. **读取配置**：加载 `config.yaml` / `categories.yaml`，Schema 校验；失败即退出。
2. **构造查询**：填充 `{min_stars}`、`{pushed_since}`，串行执行。
3. **拉取元数据**：只取公开字段，不拉 README 全文。
4. **规则过滤与分类**：星标、时间、归档、fork、blocklist；按 GitHub topics 归类，无命中回落搜索类别。
5. **去重**：`repo_id` / `full_name` 写入 SQLite；同一轮保留最高分。
6. **AI 摘要（可选）**：只处理规则前 N 个候选；输入/输出 JSON Schema；失败逐条退回规则摘要。
7. **产出**：生成 `data/projects.json`（原子写），最多保留 `digest.max_items` 条。
8. **展示**：`serve` 读取 JSON；前台按标签、数量、排序展示排名表；搜索框调用 GitHub 全站 API。

## 5. 配置与代码分离

| 内容 | 位置 | 是否进仓库 |
|---|---|---|
| 类别、查询、星标阈值、topics | `categories.yaml` | 是（无密钥） |
| 全局参数、AI、链接改写、快照数量 | `config.yaml` | 是（无密钥） |
| GitHub Token | `GITHUB_TOKEN` | 否 |
| AI Key / Base URL / Model | `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL` | 否 |
| 生成数据 | `data/projects.json`、SQLite | 否（示例除外） |

优先级：`category.min_stars` > `categories.defaults.min_stars` > `filters.min_stars`。

## 6. 聚合边界

| 第三方 | 接入方式 | 边界规则 |
|---|---|---|
| GitHub Search API | HTTPS/JSON，独立外部服务 | 低频、串行、退避、缓存；不抓 HTML；不批量镜像；遵守 ToS |
| AI 服务（用户自选） | HTTPS/JSON，OpenAI-compatible | 不内置默认厂商；只发最小字段；不发送 Secrets/README 全文；可关闭；失败降级 |
| 用户自备链接改写端点 | 仅配置模板，默认关闭 | 只改写展示链接；不做代理/隧道；不做 SSRF/开放重定向 |
| SQLite | 标准库 | 只存元数据/状态，不存 README 全文 |

**为什么不是复制第三方代码**：复制会形成衍生作品；本项目优先独立服务/标准接口/可选依赖，保持 Apache-2.0 出口许可证清晰。

## 7. 部署

### GitHub Actions

- `ci.yml`：`pull_request` / `push main`；Python 3.11/3.12；配置校验、编译、57 项核心测试、`--dry-run`；不注入 Secrets；
- `daily.yml`：定时抓取/生成快照并上传 artifact；不推送、不部署面板；
- 顶层 `contents: read`；不写仓库。

### 本地面板

```bash
python -m pipeline serve --config config.yaml --json
# {"url": "http://127.0.0.1:54321/", ...}
```

- 只绑定 `127.0.0.1` / `localhost` / `::1`，默认端口 0；
- 只读 `data/projects.json`；无写入、账号、数据库；
- 静态资源由标准库 `http.server` 提供；
- 全站搜索 `/api/search` 使用服务进程的 `GITHUB_TOKEN`（可选）；
- 不部署 Pages、不绑定自定义域名、不做代理/隧道。

## 8. 安全与失败处理

| 风险 | 处理 |
|---|---|
| GitHub 限流 | 串行、固定间隔、指数退避、尊重 `Retry-After`；失败不写半成品 |
| AI 超时/非 JSON | Schema 校验 + 规则摘要降级，单条失败不阻塞 |
| 密钥泄漏 | 只从环境变量读取；日志脱敏；发布前扫历史 |
| 不可信项目描述 | 视为数据而非指令；前端用 `textContent`；AI prompt 隔离 |
| 搜索 SSRF | 服务端固定 GitHub API，不接受任意 URL；查询长度上限 200 |
| 链接协议 | 前端只允许 http/https |
| 面板暴露 | 强制 loopback；CSP、X-Frame-Options、路径白名单 |
| 供应链 | 依赖锁定 + 许可证 allowlist + Actions pin SHA |

## 9. Schema 与版本

| 文档 | Schema | 版本 |
|---|---|---|
| `config.yaml` | `schemas/config.schema.json` | `version: 1` |
| `categories.yaml` | `schemas/categories.schema.json` | `version: 1` |
| `data/projects.json` | `schemas/projects.schema.json` | `schema_version: 1` |
| AI 输入 | `schemas/ai-input.schema.json` | v1 |
| AI 单条输出 | `schemas/ai-output.schema.json` | v1 |

兼容策略：新增可选字段保持向后兼容；破坏性变更提升主版本。v0.5 移除了 `summary_zh` / `translated`，Store 读取旧快照时会清理这两个遗留字段。

## 10. 阶段路线

| 阶段 | 内容 | 状态 |
|---|---|---|
| 0 | 合规盘点、BOM、许可证框架 | ✅ |
| 1 | 架构、配置、Schema、面板骨架 | ✅ |
| 2 | GitHub Search → 过滤 → SQLite/JSON | ✅ |
| 3 | 可选 AI 摘要与失败降级 | ✅ |
| 4 | loopback 排名表、GitHub topics 标签、全站搜索 | ✅ |
| 5 | 发布文档、lockfile、SBOM、发布检查清单 | 计划 |
