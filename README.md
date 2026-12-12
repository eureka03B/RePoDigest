# RePoDigest

> **非官方项目**：RePoDigest 是一个开源的 GitHub 项目发现与摘要工具，与 GitHub、DeepSeek 及其关联公司无隶属或背书关系。

RePoDigest 通过低频定时任务查询 GitHub 公开项目元数据，按 GitHub topics 与星标筛选，可选调用 AI 生成简短摘要；结果以本地只读排名表展示。它**不提供、不分发、不运营任何 VPN、代理、镜像或网络加速服务**。

> **项目状态：v0.5 可编辑本地面板。** 已移除 MCP、Webhook 与推送功能；面板支持 GitHub 标签搜索、自选标签、显示数量、全站搜索和双击复制 URL。示例默认关闭 AI，配置 `AI_*` 环境变量并打开 `ai.enabled` 后启用。

## 它做什么

- 读取 `config.yaml` 与 `categories.yaml`，把发现类别、星标阈值、快照数量、AI 开关与代码分离；
- 低频调用 GitHub Search API，规则过滤在前，AI 精选/摘要在后；
- 用 SQLite 去重，输出 `data/projects.json`；
- 按 GitHub repository topics 归类，未命中时回落到搜索类别；
- `python -m pipeline serve` 启动只绑定 loopback 的本地排名表面板；
- 面板支持 `#topic` 标签筛选、标签搜索、显示数量、GitHub 全站搜索；
- 可选 AI 只处理规则筛出的前 N 个候选，输出经 JSON Schema 校验；
- 所有 Token、AI Key 只走环境变量 / GitHub Secrets。

## 它不做什么

- 不提供 MCP / Agent API；
- 不提供 Webhook、邮件、推送或任何通知功能；
- 不内置、不打包、不分发、不运营任何 VPN、代理、镜像、加速插件或订阅；
- 不提供开放代理、SSRF 入口、凭据转发或规避网络监管的能力；
- 不刷星、不高频爬取、不批量镜像 GitHub、不实质替代 GitHub 服务；
- 不复制无许可证仓库的代码/README/数据；
- 不使用 GitHub/DeepSeek Logo 或名称暗示官方背书。

架构与数据流见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

## 目录结构

```text
RePoDigest/
├── .github/workflows/ci.yml      # PR 测试
├── .github/workflows/daily.yml   # 每日抓取/生成快照
├── data/                         # JSON / SQLite（示例已提交）
├── docs/                         # 架构、配置、合规文档
├── pipeline/                     # CLI、GitHub 客户端、过滤、存储、面板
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

PR CI（`.github/workflows/ci.yml`）：

- Python 3.11 / 3.12 矩阵；
- 配置 Schema 校验、编译、57 项核心单元/端到端测试、`--dry-run`；
- 不注入 Secrets、不调用真实 GitHub/AI、不做 Pages 部署。

第一波测试的完整记录见 [`docs/TESTING.md`](docs/TESTING.md)。

## 本地面板（推荐）

```bash
python -m pipeline serve --config config.yaml --json
# {"url": "http://127.0.0.1:54321/", "host": "127.0.0.1", "port": 54321, ...}
```

- 只绑定 `127.0.0.1` / `localhost` / `::1`，默认端口 `0` 自动选择空闲端口；
- 精选快照只读 `data/projects.json`；文件不存在时显示空面板；
- 排名表固定为“排名 / 项目名称 / 项目简介与功能”，竖向依次展示；
- 每行展示完整 description、GitHub topics、Stars/Forks、language、license、homepage；
- 分类使用 GitHub repository topics 的 `#topic` 标签形式；
- 标签栏支持搜索 GitHub topics，并可多选标签筛选；
- “显示数量”可调整当前展示条数，设置保存在浏览器 localStorage；
- 搜索框调用 GitHub Search API，范围是整个 GitHub，不是只过滤精选；
- 双击排名行复制项目 GitHub 规范 URL；
- 不提供公网访问、自定义域名、GitHub Pages 或反向代理；
- 不读取 Secrets，不做 SSRF/开放重定向；全站搜索使用服务进程的 `GITHUB_TOKEN`（可选）。

Agent 可以后台启动该命令，读取 stdout 第一行 JSON，把 `url` 交给用户。

### AI 摘要（可选）

- 只对规则评分前 `ai.max_candidates` 个候选调用，控制成本；
- 输入见 `schemas/ai-input.schema.json`：仅标题、截断描述、topics、语言、star、URL，不含 README/源码/Secrets；
- 输出见 `schemas/ai-output.schema.json`：`category`、`score`、`summary_original`；
- **不提供 AI 翻译**：摘要保持项目原文语言；
- 超时、HTTP 错误、非 JSON、Schema 不合法或未知类别都会退回规则摘要，单条失败不阻塞整批；
- 默认示例关闭 AI。

## 配置与 Secrets

- `config.example.yaml`：发现、过滤、AI、链接改写、快照数量；
- `categories.example.yaml`：类别、查询模板、每类阈值、GitHub topics 与 AI 提示；
- `config.yaml` / `categories.yaml`：用户复制后编辑，**不含密钥**；
- Secrets / 环境变量：`GITHUB_TOKEN`、`AI_API_KEY`；
- Variables：`AI_BASE_URL`、`AI_MODEL`；
- `.env` 仅本地使用，已被 `.gitignore` 忽略。

详见 [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md)。

## 合规声明

1. **非官方声明**：本项目为非官方开源工具，与 GitHub、DeepSeek 及其关联公司无隶属或背书关系。
2. **合规使用**：仅用于合法发现、浏览和获取开源项目信息；使用者应遵守所在地法律法规及 GitHub 服务条款。
3. **加速功能免责**：本项目不提供、不分发、不运营任何 VPN、代理或网络加速服务；`link_rewrite` 仅为默认关闭的展示链接改写配置契约。
4. **许可证与第三方**：本项目以 Apache-2.0 发布；第三方组件许可证见 `THIRD_PARTY_LICENSES.md`；保留原始版权声明。
5. **密钥与隐私**：本项目不收集用户密钥；Token、API Key 等应存放在 GitHub Secrets 或环境变量中。
6. **内容版权**：展示内容仅包含项目元数据、链接和 AI 生成摘要；不主张对第三方项目内容享有权利，不复制 README 全文。
7. **无担保**：本项目按“现状”提供，不提供任何明示或默示担保；使用风险由使用者自行承担。
8. **法律意见免责**：以上声明为工程合规提示，不构成法律意见；涉及具体许可证或当地法规请咨询执业律师。

## 许可证

Apache-2.0，见 [`LICENSE`](LICENSE)。第三方声明见 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) 与 [`docs/compliance/`](docs/compliance/)。

---

维护者：RePoDigest contributors。项目名与文档均为非官方工程实践，不代表任何公司立场。
