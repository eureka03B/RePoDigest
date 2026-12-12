# RePoDigest

> **非官方项目**：RePoDigest 是一个开源的 GitHub 项目发现与定时摘要工具，与 GitHub、DeepSeek 及其关联公司无隶属或背书关系。

RePoDigest 通过低频定时任务查询 GitHub 公开项目元数据，按自定义类别与星标阈值筛选，可选调用 AI 生成简短摘要/中文翻译，并输出静态 JSON、通用 Webhook、本地只读面板或 MCP 只读工具。它**不提供、不分发、不运营任何 VPN、代理、镜像或网络加速服务**。

> **项目状态：v0.4 本地只读面板。** GitHub Search → 规则过滤 → SQLite/JSON 去重 → 可选 AI 摘要/翻译 → Webhook 已实现；`serve` 可启动只绑定 loopback 的本地面板，并把 URL 交给 agent；不部署 GitHub Pages。示例默认关闭 AI。

## 它做什么

- 读取 `config.yaml` 与 `categories.yaml`，把类别、星标阈值、每日推送数量、翻译开关、推送通道与代码分离；
- 低频调用 GitHub Search API，规则过滤在前，AI 精选在后；
- 用 SQLite/JSON 去重，输出 `data/projects.json`；
- 通过用户自备的通用 Webhook 推送摘要；
- `python -m pipeline serve` 启动本地只读面板，agent 可读取 `--json` 输出的本地 URL；
- 通过 MCP 暴露只读工具（V1），同时保留 CLI + JSON 契约，兼容多家 Agent；
- 可选 AI 只处理规则筛出的前 N 个候选，输出经 JSON Schema 校验；
- 所有 Token、AI Key、Webhook URL 只走环境变量 / GitHub Secrets。

## 它不做什么

- 不内置、不打包、不分发、不运营任何 VPN、代理、镜像、加速插件或订阅；
- 不提供开放代理、SSRF 入口、凭据转发或规避网络监管的能力；
- 不刷星、不高频爬取、不批量镜像 GitHub、不实质替代 GitHub 服务；
- 不复制无许可证仓库的代码/README/数据；
- 不使用 GitHub/DeepSeek Logo 或名称暗示官方背书。

架构与数据流见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

## 目录结构

```text
RePoDigest/
├── .github/workflows/daily.yml   # 每日抓取/推送（最小权限）
├── adapters/mcp/                 # V1 只读 MCP adapter（stdio）
├── data/                         # 生成的 JSON / SQLite（示例已提交）
├── docs/                         # 架构、配置、合规文档
├── pipeline/                     # 核心 CLI、GitHub 客户端、过滤、存储、推送
├── schemas/                      # 配置/分类/AI 输入输出/项目输出 Schema
├── tests/                        # 单元测试 + 假数据端到端测试
├── web/                          # 本地面板静态资源
├── categories.example.yaml
├── config.example.yaml
├── LICENSE                       # Apache-2.0
└── THIRD_PARTY_LICENSES.md       # 发布前生成/复核
```

## 快速开始

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"

cp config.example.yaml config.yaml
cp categories.example.yaml categories.yaml

# 可选：本地 GitHub Token；Actions 中自动注入
export GITHUB_TOKEN="..."
# 可选：通用 Webhook；不配置则跳过推送
export WEBHOOK_URL="https://..."
# 可选：AI（需同时把 config.yaml 的 ai.enabled 改为 true）
export AI_API_KEY="..."
export AI_BASE_URL="https://api.example.com/v1"
export AI_MODEL="..."

python -m pipeline validate-config --config config.yaml --categories categories.yaml
python -m pipeline run --config config.yaml --categories categories.yaml --dry-run
python -m pipeline run --config config.yaml --categories categories.yaml --json

# 输出：data/projects.json + data/repodigest.sqlite3（后者不入库）

# 启动本地只读面板；--json 先输出 agent 可捕获的 URL
python -m pipeline serve --config config.yaml --json
```

运行测试：

```bash
python -m unittest discover -s tests -v
```

PR 第一波 CI（`.github/workflows/ci.yml`）：

- Python 3.11 / 3.12 矩阵；
- 配置 Schema 校验、编译、66 项核心单元/端到端测试、`--dry-run`；
- **MCP/Agent API 测试第一波暂停**（代码保留，检查不启用）；
- 不注入 Secrets、不调用真实 GitHub/AI、不做 Pages 部署。

第一波测试的完整记录见 [`docs/TESTING.md`](docs/TESTING.md)。

## 本地面板（推荐）

```bash
python -m pipeline serve --config config.yaml --json
# {"url": "http://127.0.0.1:54321/", "host": "127.0.0.1", "port": 54321, ...}
```

- 只绑定 `127.0.0.1` / `localhost` / `::1`，默认端口 `0` 自动选择空闲端口；
- 精选快照只读 `data/projects.json`；文件不存在时显示空面板；
- 类别优先按 GitHub repository topics 匹配，未命中时回落到搜索类别；
- 搜索框调用 GitHub Search API，范围是整个 GitHub，不是只过滤 10 条精选；
- 精选卡片展示完整 description、topics、stars/forks、language、license、homepage；
- 双击卡片复制项目 GitHub URL；
- 不提供公网访问、自定义域名、GitHub Pages 或反向代理；
- 不读取 Secrets，不做 SSRF/开放重定向；全站搜索使用服务进程的 `GITHUB_TOKEN`（可选，未设置时受匿名限流）。

Agent 可以后台启动该命令，读取 stdout 第一行 JSON，把 `url` 交给用户。

### AI 摘要/翻译（可选）

- 只对规则评分前 `ai.max_candidates` 个候选调用，控制成本；
- 输入见 `schemas/ai-input.schema.json`：仅标题、截断描述、topics、语言、star、URL，不含 README/源码/Secrets；
- 输出见 `schemas/ai-output.schema.json`：`category`、`score`、`summary_original`、`summary_zh`、`translated`；
- `translate=false` 时强制 `summary_zh=null`；`translate=true` 时必须返回中文摘要；
- 超时、HTTP 错误、非 JSON、Schema 不合法或未知类别都会退回规则摘要，单条失败不阻塞整批；
- 默认示例关闭 AI；设置 `ai.enabled: true` 并配置 `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL` 后启用。

MCP adapter（V1，只读）：

```bash
pip install -e ".[mcp]"
python -m pipeline mcp --config config.yaml
# 也可直接运行：python -m adapters.mcp
```

MCP 读取 `data/projects.json`；文件不存在时返回空快照。可用 `REPODIGEST_PROJECTS_JSON` 指向其他快照。`python -m pipeline mcp` 会读取 `config.yaml` 中的 `mcp` 段并设置该环境变量。详见 [`adapters/mcp/README.md`](adapters/mcp/README.md)。

## 配置与 Secrets

- `config.example.yaml`：全局配置（发现、过滤、AI、推送、链接改写、MCP）；
- `categories.example.yaml`：类别、查询模板、每类阈值与 AI 提示；
- `config.yaml` / `categories.yaml`：用户复制后编辑，**不含密钥**；
- Secrets / 环境变量：`GITHUB_TOKEN`、`AI_API_KEY`、`WEBHOOK_URL`、`WEBHOOK_HMAC_SECRET`；
- Variables：`AI_BASE_URL`、`AI_MODEL`；
- `.env` 仅本地使用，已被 `.gitignore` 忽略。

详见 [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md)。

## V1 MCP 边界

- 独立进程、stdio、只读；
- 只读本地 `data/projects.json`，不访问网络、不读取 Secrets；
- 提供 `search_projects` / `get_project` / `get_digest` 三个工具；
- 不提供写入、抓取、推送或代理能力；
- 通过 `pip install -e ".[mcp]"` 安装可选依赖，核心 CLI 不依赖 MCP SDK。

## 合规声明

1. **非官方声明**：本项目为非官方开源工具，与 GitHub、DeepSeek 及其关联公司无隶属或背书关系。
2. **合规使用**：仅用于合法发现、浏览和获取开源项目信息；使用者应遵守所在地法律法规及 GitHub 服务条款。
3. **加速功能免责**：本项目不提供、不分发、不运营任何 VPN、代理或网络加速服务；任何第三方加速插件/镜像均由用户自行选择并承担风险。`link_rewrite` 仅为默认关闭的展示链接改写配置契约。
4. **许可证与第三方**：本项目以 Apache-2.0 发布；第三方组件许可证见 `THIRD_PARTY_LICENSES.md`；保留原始版权声明。
5. **密钥与隐私**：本项目不收集用户密钥；Token、API Key、Webhook 等应存放在 GitHub Secrets 或环境变量中。
6. **内容版权**：推送与展示内容仅包含项目元数据、链接和 AI 生成摘要；不主张对第三方项目内容享有权利，不复制 README 全文。
7. **无担保**：本项目按“现状”提供，不提供任何明示或默示担保；使用风险由使用者自行承担。
8. **法律意见免责**：以上声明为工程合规提示，不构成法律意见；涉及具体许可证或当地法规请咨询执业律师。

## 许可证

Apache-2.0，见 [`LICENSE`](LICENSE)。第三方声明见 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) 与 [`docs/compliance/`](docs/compliance/)。

---

维护者：RePoDigest contributors。项目名与文档均为非官方工程实践，不代表任何公司立场。
