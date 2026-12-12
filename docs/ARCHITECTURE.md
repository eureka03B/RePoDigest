# RePoDigest 架构设计

> 状态：v0.4 本地面板。GitHub Search、规则过滤、去重、Webhook、可选 AI 与只读 loopback 面板已实现。
>
> 项目为非官方工具。本文不构成法律意见；许可证与合规判断见 [`compliance/LICENSE_DECISION.md`](compliance/LICENSE_DECISION.md)。

## 1. 目标与非目标

### 目标

1. 用**低频定时任务**而不是实时抓取发现 GitHub 开源项目；
2. 类别、星标阈值、每日推送数量、翻译开关、推送通道全部配置化；
3. 规则过滤在前，AI 精选/摘要/翻译在后，AI 不可用时降级；
4. 核心是稳定 CLI + 版本化 JSON；Agent 通过 MCP 或 CLI 接入；
5. 纯源码 + GitHub Actions，Fork 后填 Secrets 即可运行；
6. 不内置、不分发、不运营任何网络通道或加速服务。

### 非目标

- 不做 GitHub 网页代理、镜像站、VPN、隧道或订阅分发；
- 不做实时搜索、全量镜像、批量转载 README；
- 不刷星、不做社交裂变、不替代 GitHub 原生推荐；
- 不绑定 DSH 单一生态；V1 不写 DSH 原生插件；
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
    CLI -. "可选：摘要" .-> WH["用户 Webhook"]
    JSON --> MCP["adapters/mcp<br/>只读 stdio"]
    MCP --> AGENT["MCP-compatible Agents"]
    JSON --> WEB["pipeline serve<br/>本地只读面板"]
    LR["link_rewrite<br/>默认关闭"] -. "仅展示链接" .-> WEB
```

关键点：

- GitHub API 是**唯一发现源**；不抓取 GitHub HTML，不调用第三方 Trending 站点。
- AI 是**可选增强**，不是流水线前置条件；失败时使用规则摘要。
- MCP adapter 是**独立进程**，只读本地 JSON，不访问网络。
- `link_rewrite` 只影响 Web 展示链接，不影响抓取链路，默认关闭。

## 3. 模块与目录

| 路径 | 职责 | 阶段 |
|---|---|---|
| `pipeline/cli.py` | `validate-config` / `run` / `mcp` 入口 | 2 ✅ |
| `pipeline/config.py` | YAML 加载、Schema 校验、类别解析 | 2 ✅ |
| `pipeline/runner.py` | 流水线编排、去重、推送、摘要输出 | 2 ✅ |
| `pipeline/github.py` | Search API、限流、退避、条件请求 | 2 ✅ |
| `pipeline/models.py` | `RepoMeta` / `Candidate` 领域对象 | 2 ✅ |
| `pipeline/classify.py` | 按 GitHub repository topics 分类；无命中回落到搜索类别 | 4 ✅ |
| `pipeline/filters.py` | 星标/时间/归档/fork/blocklist/关键词/规则评分 | 2 ✅ |
| `pipeline/store.py` | SQLite 去重、状态、JSON 原子写出 | 2 ✅ |
| `pipeline/ai.py` | AI 分类/摘要/翻译、结构化输出校验、逐条降级 | 3 ✅ |
| `pipeline/notify.py` | 通用 Webhook、HMAC 签名、有界重试 | 2 ✅ |
| `pipeline/link_rewrite.py` | 纯函数：展示链接改写（本地面板） | 4 ✅ |
| `adapters/mcp/store.py` | 只读快照的过滤/排序纯函数 | 1 ✅ |
| `adapters/mcp/server.py` | MCP stdio 工具封装 | 1 ✅ |
| `pipeline/serve.py` | 仅 loopback 的只读 HTTP 面板 + `/api/projects` | 4 ✅ |
| `web/` | 本地面板静态资源（原生 HTML/CSS/JS） | 4 ✅ |
| `schemas/` | 配置/分类/AI 输入输出/项目输出的 JSON Schema | 3 ✅ |
| `data/` | 生成的 JSON 与 SQLite；示例快照 | 1 ✅ |

## 4. 数据流

1. **读取配置**：加载 `config.yaml` 与 `categories.yaml`，用 JSON Schema 校验；失败即退出，不产生半成品。
2. **构造查询**：把 `{min_stars}`、`{pushed_since}` 填入每个类别的 GitHub Search 查询；串行执行，控制请求间隔。
3. **拉取元数据**：只取公开仓库字段（`full_name`、`description`、`html_url`、`stars`、`language`、`topics`、`pushed_at`、`archived`、`fork`、`license`）；不拉 README 全文。
4. **规则过滤与分类**：星标、更新时间、归档、fork、owner/repo blocklist；按 GitHub topics 将仓库归到最匹配类别，无命中回落到搜索类别；规则过滤在 AI 之前。
5. **去重**：以 `repo_id` / `full_name` 为主键写入 SQLite；`notified_at` 记录已推送项目；同一轮内按 `repo_id` 去重并保留最高分。
6. **AI 增强（可选）**：只对规则前 N 个候选发送最小字段；输入输出均走 JSON Schema；超时、非 JSON、未知 category、翻译开关不一致时逐条退回规则摘要。
7. **产出**：生成 `data/projects.json`（原子写）；按 `digest.max_items` 与 `min_score` 选取推送项。
8. **推送/展示**：通用 Webhook 推送；MCP 读取同一 JSON；`serve` 在 loopback 上提供只读面板。

## 5. 配置与代码分离

| 内容 | 位置 | 是否进仓库 | 说明 |
|---|---|---|---|
| 类别、查询、星标阈值 | `categories.yaml` | 是（无密钥） | 用户可提交自己的分类 |
| 全局参数、AI/推送开关 | `config.yaml` | 是（无密钥） | 从示例复制 |
| GitHub Token | `GITHUB_TOKEN` | 否 | Actions 自动注入；本地用环境变量 |
| AI Key / Base URL / Model | `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL` | 否 | Key 用 Secrets；URL/Model 用 Variables |
| Webhook URL / HMAC | `WEBHOOK_URL` / `WEBHOOK_HMAC_SECRET` | 否 | URL 可能含 token，按密钥处理 |
| 生成数据 | `data/projects.json`、SQLite | 否（示例除外） | 由流水线生成 |

优先级：`category.min_stars` > `categories.defaults.min_stars` > `filters.min_stars`；已在 `pipeline/config.py` 与测试中固定。

## 6. 聚合边界

| 第三方 | 接入方式 | 边界规则 |
|---|---|---|
| GitHub Search API | HTTPS/JSON，独立外部服务 | 低频、串行、退避、缓存；不抓 HTML；不批量镜像；遵守 ToS |
| AI 服务（用户自选） | HTTPS/JSON，OpenAI-compatible | 不内置默认厂商；只发最小字段；不发送 Secrets/README 全文；可关闭；失败降级 |
| MCP Python SDK | 可选 extra，独立 adapter 进程 | 不进入核心依赖；只读；不访问网络；不共享内部对象 |
| DSH | 通过 MCP 或 CLI 接入 | V1 不引入 DSH SDK；不复制清单/类型定义 |
| 用户自备链接改写端点 | 仅配置模板，默认关闭 | 不实现代理/隧道；只改写展示链接；不做 SSRF/开放重定向 |
| SQLite | 标准库，进程内 | 公共领域；只存元数据/状态，不存 README 全文 |

**为什么不是“把第三方代码复制进来”：** 复制会形成衍生作品并触发上游许可证义务；本项目优先采用独立服务/标准接口/可选依赖，保持 Apache-2.0 出口许可证清晰。对 GPL/AGPL/LGPL 不依赖“子进程一定安全”的假设，优先替换。

### 6.1 可插拔接口（设计；V1 只实现 GitHub Search）

| 扩展点 | V1 状态 | 接入方式 | 边界 |
|---|---|---|---|
| `DiscoverySource` | 仅 `github_search` | 未来可接独立 HTTP 服务，返回统一 `RepoMeta` JSON | 不复制第三方代码；遵守其 API/ToS；不把其数据批量再分发 |
| `AIProvider` | OpenAI-compatible | 独立 HTTPS 服务，用户自选 | 只发最小字段；不内置默认厂商；失败降级 |
| `Notifier` | 通用 Webhook | 独立 HTTPS 端点 | 只发摘要/链接；URL 当密钥；有界重试 |
| `LinkRewriter` | 配置模板，默认关闭 | 纯函数，仅 Web 展示层 | 只改写展示链接；不做服务端请求/代理/隧道 |
| **网络加速插件** | **不提供代码接口** | 用户在自己的运行环境中自行处理 | 项目不读取、不分发、不推荐、不运营任何代理/VPN/镜像服务；不提供默认端点 |

> 说明：本项目不把“网络加速”设计成可加载的代码插件，也不提供 `ACCELERATOR_URL` 之类的抓取通道。唯一相关能力是 `link_rewrite` 展示链接模板，默认关闭，且不改变 GitHub API 抓取链路。

新增发现源的准入条件：许可证允许、接口稳定、允许低频调用、无需复制代码、不会要求转发用户凭据；否则不接入。

## 7. 部署拓扑

### GitHub Actions（阶段 3/4）

- `ci.yml`：`pull_request` / `push main`；Python 3.11/3.12 矩阵，配置校验、编译、66 项核心单测、`--dry-run`；MCP/Agent API 检查第一波暂停；不注入 Secrets；
- `daily.yml`：`schedule` + `workflow_dispatch`；
- 顶层 `permissions: contents: read`；
- 部署 job 才申请 `pages: write` / `id-token: write`；
- 不在日志打印 Secrets；不使用 `pull_request_target` 执行不可信代码；
- 阶段 3：运行流水线（含可选 AI），上传 `data/` 与 `web/data/` 产物；
- 不把生成数据强推到仓库（避免 `contents: write`）；`serve` 只在本机运行，不进 Actions。

### 本地

```bash
python -m pipeline validate-config --config config.yaml --categories categories.yaml
python -m pipeline run --config config.yaml --categories categories.yaml
python -m adapters.mcp                                                     # 需要 .[mcp]
```

### 本地面板

```bash
python -m pipeline serve --config config.yaml --json
# {"url": "http://127.0.0.1:54321/", ...}
```

- 只绑定 `127.0.0.1` / `localhost` / `::1`，默认端口 0 自动选择；
- 精选快照只读 `data/projects.json`；`/api/search` 调用 GitHub 全站搜索；
- 无写入、无账号、无数据库；
- 静态 HTML/CSS/JS 由 Python 标准库 `http.server` 提供；
- 不部署 GitHub Pages、不绑定自定义域名、不做代理/隧道；
- Agent 可后台启动并读取 stdout 第一行 JSON 中的 `url`。

## 8. 安全与失败处理

| 风险 | 处理 |
|---|---|
| GitHub 限流/二级限流 | 串行、固定间隔、指数退避、尊重 `Retry-After`；失败不写半成品 |
| AI 超时/返回非 JSON | 结构化校验 + 降级规则摘要；不重试到无限 |
| Webhook 失败 | 有界重试；不把 Secret 写日志；失败不影响数据落盘 |
| 密钥泄漏 | 只从环境变量读取；日志脱敏；发布前扫历史 |
| 不可信项目描述 | 视为数据而非指令；AI prompt 明确隔离；Web 输出转义 |
| 链接改写 SSRF/开放重定向 | 只做字符串模板；默认关闭；只允许 `https`；不服务端请求 |
| MCP 数据污染 | 只读本地快照；不自动下载；不暴露写入工具 |
| 供应链 | 依赖锁定 + 许可证 allowlist + Actions pin SHA |

## 9. Schema 与版本

| 文档 | Schema | 版本 |
|---|---|---|
| `config.yaml` | `schemas/config.schema.json` | `version: 1` |
| `categories.yaml` | `schemas/categories.schema.json` | `version: 1` |
| `data/projects.json` | `schemas/projects.schema.json` | `schema_version: 1` |
| AI 输入 | `schemas/ai-input.schema.json` | v1 |
| AI 单条输出 | `schemas/ai-output.schema.json` | v1 |

兼容策略：新增可选字段保持向后兼容；破坏性变更提升主版本并在 README/迁移文档说明。MCP 工具参数尽量只增不改。

## 10. 阶段路线

| 阶段 | 内容 | 状态 |
|---|---|---|
| 0 | 合规盘点、BOM、许可证框架 | ✅ |
| 1 | 架构、目录、配置、Schema、MCP 只读 adapter、Actions 骨架 | ✅ |
| 2 | 最小闭环：GitHub Search → 过滤 → SQLite/JSON 去重 → Webhook | ✅ 本轮 |
| 3 | AI 分类/摘要/翻译、结构化输出、失败降级 | ✅ 本轮 |
| 4 | 本地只读面板、Agent URL、链接改写接口 | ✅ 本轮 |
| 5 | README/法务文档/发布检查清单 | 计划 |
