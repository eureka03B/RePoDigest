# 配置说明

RePoDigest 把“可调策略”和“代码”分开：

- `config.example.yaml`：全局运行参数；
- `categories.example.yaml`：类别、查询模板、类别阈值；
- Secrets / 环境变量：Token、AI Key、Webhook URL 等**只在此处**；
- JSON Schema：`schemas/*.schema.json`，由 `pipeline/config.py` 校验。

复制后编辑：

```bash
cp config.example.yaml config.yaml
cp categories.example.yaml categories.yaml
```

`config.yaml` / `categories.yaml` 不含密钥，可以提交到仓库；`.env` 不要提交。

## 1. 配置优先级

| 参数 | 优先级（高 → 低） |
|---|---|
| 类别星标阈值 | `categories[].min_stars` → `categories.defaults.min_stars` → `filters.min_stars` |
| 类别时间窗口 | `categories[].max_age_days`（如配置）→ `categories.defaults.max_age_days` |
| 每类候选上限 | `categories[].per_category_limit`（如配置）→ `categories.defaults.per_category_limit` |
| 每日推送数量 | `digest.max_items`（总量）与 `notify.webhook.max_items`（通道上限）取较小值 |

> 这些规则已在 `pipeline/config.py` 实现，并由测试固定。

## 2. `config.yaml` 字段

### 2.1 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `version` | `1` | 配置 schema 版本 |
| `timezone` | string | 展示/推送时区，默认 `Asia/Shanghai` |

### 2.2 `paths`

| 字段 | 默认 | 说明 |
|---|---|---|
| `data_dir` | `data` | 数据目录 |
| `database` | `data/repodigest.sqlite3` | 去重/状态库 |
| `projects_json` | `data/projects.json` | 主输出 |
| `public_json` | `web/data/projects.json` | 本地面板数据副本 |

### 2.3 `discovery`

| 字段 | 默认 | 说明 |
|---|---|---|
| `lookback_days` | `14` | 查询窗口，用于生成 `pushed:>=YYYY-MM-DD` |
| `per_page` | `30` | GitHub Search 每页数量（1–100） |
| `max_pages_per_category` | `1` | 每类最多翻页数，控制请求量 |
| `request_interval_seconds` | `2.5` | 串行请求间隔，避免触发限流 |
| `timeout_seconds` | `20` | 单请求超时 |
| `max_retries` | `3` | 有界重试次数 |
| `sort` | `stars` | `stars` / `forks` / `updated` |
| `order` | `desc` | `asc` / `desc` |
| `user_agent` | 项目地址 | 可识别 UA，便于 GitHub 联系/诊断 |

### 2.4 `filters`

| 字段 | 默认 | 说明 |
|---|---|---|
| `min_stars` | `300` | 全局最低星标 |
| `max_age_days` | `30` | 最近推送超过该天数的项目丢弃 |
| `exclude_archived` | `true` | 排除归档仓库 |
| `exclude_forks` | `true` | 排除 fork |
| `blocked_owners` | `[]` | 排除 owner（大小写不敏感） |
| `blocked_repos` | `[]` | 排除 `owner/repo` |

### 2.5 `ai`

| 字段 | 默认 | 说明 |
|---|---|---|
| `enabled` | `false` | 打开后需要 `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL`；缺失时自动退回规则摘要 |
| `provider` | `openai-compatible` | V1 只支持 OpenAI-compatible 协议 |
| `base_url_env` | `AI_BASE_URL` | 从该环境变量读取 Base URL |
| `api_key_env` | `AI_API_KEY` | 从该环境变量读取 Key |
| `model_env` | `AI_MODEL` | 从该环境变量读取模型名 |
| `translate` | `true` | 翻译开关；false 时强制 `translated=false`、`summary_zh=null` |
| `max_candidates` | `10` | 每次最多送给 AI 的候选数，控制成本；按规则分数取前 N |
| `timeout_seconds` | `60` | AI 请求超时 |
| `max_summary_chars` | `280` | 摘要最大字符数 |
| `description_chars` | `500` | 发送给 AI 的描述截断长度 |
| `fallback` | `rule` | AI 失败/超时/输出不合法时退回规则摘要 |

> AI 已实现（阶段 3）。发送前会用 `schemas/ai-input.schema.json` 校验：只包含标题、截断描述、topics、语言、star 数、URL，不发送 README 全文、源码、Secrets 或用户隐私。
>
> 输出必须通过 `schemas/ai-output.schema.json`；任何字段不合法、未知 category、翻译开关不一致、超时或 HTTP 错误，都只让该条退回规则摘要，不阻塞整批。

### 2.6 `digest`

| 字段 | 默认 | 说明 |
|---|---|---|
| `max_items` | `10` | 每日最多推送/展示项目数 |
| `min_score` | `0.6` | AI/规则评分下限 |
| `include_without_ai` | `true` | AI 关闭时是否仍输出规则筛选结果；false 则 selected=0 |

### 2.7 `notify`

| 字段 | 默认 | 说明 |
|---|---|---|
| `channels` | `["webhook"]` | V1 仅通用 Webhook |
| `webhook.enabled` | `true` | 是否推送 |
| `webhook.url_env` | `WEBHOOK_URL` | 从环境变量读取，URL 可能含 token |
| `webhook.hmac_secret_env` | `WEBHOOK_HMAC_SECRET` | 可选 HMAC 签名 |
| `webhook.timeout_seconds` | `15` | 推送超时 |
| `webhook.max_items` | `10` | 单次推送上限 |

### 2.8 `link_rewrite`（默认关闭）

| 字段 | 默认 | 说明 |
|---|---|---|
| `enabled` | `false` | 默认关闭 |
| `template` | `""` | 例如 `https://<user-host>/{owner}/{repo}` |
| `allowed_schemes` | `["https"]` | 只允许 HTTPS |

**边界**：只改写 Web 展示链接，不改变 GitHub API 抓取链路；不实现代理/隧道/镜像同步；不提供默认端点；不做服务端请求，避免 SSRF/开放重定向。开启前请自行确认当地法律与服务条款。

### 2.9 `mcp`

| 字段 | 默认 | 说明 |
|---|---|---|
| `enabled` | `true` | `repodigest mcp` 是否允许启动；false 时命令直接退出 |
| `transport` | `stdio` | V1 仅 stdio |
| `read_only` | `true` | 固定 true；不提供写工具 |
| `projects_json` | `data/projects.json` | 只读快照路径；`repodigest mcp` 会写入 `REPODIGEST_PROJECTS_JSON` |

启动方式：

```bash
python -m pipeline mcp --config config.yaml          # 读取 mcp.enabled / mcp.projects_json
# 或直接运行（需自己设置环境变量）：
REPODIGEST_PROJECTS_JSON=data/projects.json python -m adapters.mcp
```

MCP server 实际读取顺序：`REPODIGEST_PROJECTS_JSON` 环境变量 → `data/projects.json`。如使用自定义路径，请同时改 `mcp.projects_json` 与启动环境变量。

## 3. `categories.yaml` 字段

### 3.1 `defaults`

| 字段 | 默认 | 说明 |
|---|---|---|
| `min_stars` | `300` | 类别未指定时的星标阈值 |
| `max_age_days` | `30` | 类别未指定时的最大未推送天数 |
| `per_category_limit` | `10` | 每类最多进入候选的数量 |

### 3.2 `categories[]`

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 小写字母/数字/连字符，2–40 字符，全局唯一 |
| `name` | 是 | 展示名 |
| `enabled` | 是 | 是否启用 |
| `min_stars` | 否 | 覆盖默认阈值 |
| `query` | 是 | GitHub Search 查询模板 |
| `keywords` | 否 | 辅助关键词（过滤/评分） |
| `topics` | 否 | GitHub repository topics；用于跨类别重新分类，最多 20 个 |
| `ai_hint` | 否 | 给 AI 的分类提示，不发送项目正文 |

### 3.3 GitHub topics 分类

每个类别可配置 `topics`。流水线抓取仓库后，会用仓库的 GitHub topics 与各类别
topics 做精确匹配；命中数最多的类别优先，平局或完全未命中时保留搜索类别。

因此同一个仓库即使从某个 topic 查询进入，也可能被展示到更贴切的类别下。
topics 使用 GitHub 的小写连字符格式，例如 `ai-agents`、`developer-tools`。

### 3.4 查询模板

支持两个占位符：

- `{min_stars}`：该类别最终星标阈值；
- `{pushed_since}`：`lookback_days` 计算出的 `YYYY-MM-DD`。

示例：

```yaml
query: 'topic:ai-agents stars:>={min_stars} pushed:>={pushed_since} archived:false fork:false'
```

流水线会做 URL 编码与参数拼装；不要在查询里写死日期或重复 `stars:` 条件。

## 4. Secrets 与环境变量

| 名称 | 类型 | 用途 | 存放 |
|---|---|---|---|
| `GITHUB_TOKEN` | Secret | GitHub Search API | Actions 自动注入；本地环境变量 |
| `AI_API_KEY` | Secret | AI 摘要/翻译 | GitHub Secrets |
| `AI_BASE_URL` | Variable | OpenAI-compatible 端点 | Repository Variables |
| `AI_MODEL` | Variable | 模型名 | Repository Variables |
| `WEBHOOK_URL` | Secret | 推送地址 | GitHub Secrets |
| `WEBHOOK_HMAC_SECRET` | Secret | 可选签名 | GitHub Secrets |
| `REPODIGEST_PROJECTS_JSON` | 本地变量 | MCP 快照路径 | 本地环境；不要写进仓库 |

GitHub Actions 映射示例：

```yaml
env:
  GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
  AI_API_KEY: ${{ secrets.AI_API_KEY }}
  AI_BASE_URL: ${{ vars.AI_BASE_URL }}
  AI_MODEL: ${{ vars.AI_MODEL }}
  WEBHOOK_URL: ${{ secrets.WEBHOOK_URL }}
  WEBHOOK_HMAC_SECRET: ${{ secrets.WEBHOOK_HMAC_SECRET }}
```

注意：

- `GITHUB_TOKEN` 是 Actions 自动提供的，不需要手动创建；默认权限应保持只读。
- 不把 Token 拼进 URL、不写日志、不传给 AI/Webhook。
- AI 增强在阶段 3 实现；当前即使 `ai.enabled: true`，也使用规则摘要并标记 `ai_status=fallback`。示例默认关闭。

## 5. 校验与排错

```bash
python -m pipeline validate-config \
  --config config.yaml \
  --categories categories.yaml
```

成功输出 `config OK`；失败会打印 JSON Pointer 风格路径（如 `$.categories[0].query`）并退出码 2。

常见错误：

| 错误 | 处理 |
|---|---|
| `file not found` | 先复制示例文件 |
| `additionalProperties` | 删除未知字段或升级配置版本 |
| `query` 太短/太长 | 检查查询模板 |
| `link_rewrite.template` 为空但 enabled=true | 关闭或填写 `https://...` |
| `mcp.read_only` 非 true | V1 只允许 true |

## 6. 运行、输出与去重

```bash
# 只校验配置，不访问网络
python -m pipeline validate-config --config config.yaml --categories categories.yaml

# 只打印计划，不访问 GitHub、不写数据
python -m pipeline run --config config.yaml --categories categories.yaml --dry-run

# 实际运行；stdout 输出一行 JSON summary
python -m pipeline run --config config.yaml --categories categories.yaml --json

# 启动本地只读面板；stdout 第一行是可交给 agent 的 URL
python -m pipeline serve --config config.yaml --json
```

退出码：

| 退出码 | 含义 |
|---|---|
| `0` | 成功（包括部分类别失败但仍有产出；summary 中 `status=partial`） |
| `1` | 运行时失败（全部类别失败、存储/推送失败等） |
| `2` | 配置无效 |

`run --json` 的 summary 还包含 `ai_attempted` / `ai_ok`，便于核对 AI 成本与降级情况。

输出与去重：

- `data/projects.json`：当前精选快照，按分数排序并最多保留 50 条；`schemas/projects.schema.json` 校验后才原子写入；
- `web/data/projects.json`：同一内容的副本，供本地面板读取；
- `data/repodigest.sqlite3`：本地去重/状态库，不提交；
- 已成功 Webhook 推送的项目写入 `notified_at`，后续不会重复推送；
- 同一轮内按 `repo_id` 去重，保留分数最高的类别；
- JSON 会与旧快照合并，避免某天没有新项目时把页面清空。

本地面板只绑定 loopback：

- `--host` 只允许 `127.0.0.1` / `localhost` / `::1`；
- `--port 0` 自动选择空闲端口；
- 精选快照只读 `paths.projects_json`；
- `/api/search?q=...&limit=...` 会调用 GitHub Search API，范围是整个 GitHub，不是只过滤精选快照；
- 全站搜索使用服务进程的 `GITHUB_TOKEN`（推荐）；未设置时受匿名限流；
- 无公网监听、无自定义域名、无 Pages、无代理；不读取其他 Secrets。

Webhook 负载：

```json
{
  "schema_version": 1,
  "source": "RePoDigest",
  "generated_at": "2026-12-10T00:00:00+00:00",
  "count": 1,
  "items": []
}
```

若配置 `WEBHOOK_HMAC_SECRET`，请求头包含：

```text
X-RePoDigest-Signature: sha256=<hex>
```

`WEBHOOK_URL` 缺失时跳过推送（退出码仍为 0）；配置了但投递失败时有界重试后退出码 1，且不会标记为已推送。URL 不会写入日志或异常信息。

## 7. 安全规则

1. `config.yaml` / `categories.yaml` 只放策略，不放密钥；
2. `.env` 只用于本地，已忽略；
3. 不把 `WEBHOOK_URL` 写进示例或日志；
4. 不把 `AI_BASE_URL` 指向内网/元数据地址（避免 SSRF 类风险）；
5. 不开启 `link_rewrite` 指向未知第三方镜像；
6. 发布前扫描当前文件与全部历史提交。
