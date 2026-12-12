# RePoDigest

> **非官方项目**：RePoDigest 是一个开源的 GitHub 项目发现与摘要工具，与 GitHub、DeepSeek 及其关联公司无隶属或背书关系。

RePoDigest 每天自动从 GitHub 找项目，按类别和星标筛选，生成一张**本地排名表**。不需要服务器、域名或数据库，适合刚接触 GitHub、想零成本发现开源项目的人。

**当前版本：v0.5** · 不包含 MCP / Webhook / 推送 / AI 翻译。

## 零成本能做什么

| 能力 | 成本 |
|---|---|
| 本地排名表 | 0，只在本机 `127.0.0.1` 打开 |
| GitHub 项目搜索 | 0，使用 GitHub 公开 API |
| 每日自动运行 | 公开仓库通常可用 GitHub Actions 免费额度（以 GitHub 计费为准） |
| 去重/快照 | 0，本地 SQLite + JSON |
| AI 摘要 | **可选、默认关闭**；开启后由你的 AI 服务商计费 |
| 服务器/域名/备案 | **不需要** |

## 适合谁

- 刚接触 GitHub，不想研究 Actions、服务器和部署；
- 想每天看一批精选开源项目，而不是自己刷 Trending；
- 想按类别、星标过滤，并保留一份本地 JSON/排名表；
- 只在自己电脑上使用，不需要公网访问。

## 5 分钟上手

### 1. 准备

- 安装 Python 3.11 或更高版本；
- 会打开终端（Windows PowerShell / macOS Terminal / Linux Shell）。

### 2. 下载并安装

```bash
git clone https://github.com/eureka03B/RePoDigest.git
cd RePoDigest

python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -e .
```

> 不想用 git？在 GitHub 页面点 **Code → Download ZIP**，解压后进入目录，再执行 `python -m venv` 之后的命令。

### 3. 复制配置

```bash
cp config.example.yaml config.yaml
cp categories.example.yaml categories.yaml
```

Windows CMD 用：

```bat
copy config.example.yaml config.yaml
copy categories.example.yaml categories.yaml
```

### 4. 生成第一份快照

```bash
python -m pipeline run --config config.yaml --categories categories.yaml --json
```

不配置 GitHub Token 也能跑，但匿名 API 有更严格的限流。可选：

```bash
# 已安装 GitHub CLI 时
export GITHUB_TOKEN="$(gh auth token)"
```

### 5. 打开本地排名表

```bash
python -m pipeline serve --config config.yaml --json
```

终端会输出类似：

```json
{"url": "http://127.0.0.1:54321/", "host": "127.0.0.1", "port": 54321}
```

把 `url` 复制到浏览器打开即可。按 `Ctrl+C` 停止。

## 每天自动跑（可选）

1. 在 GitHub 上 **Fork** 本仓库；
2. 打开 Fork 后的 **Actions** 页面，启用 workflow；
3. 手动运行一次 `RePoDigest daily`，或等每天 09:00（北京时间）自动运行；
4. 在 Actions run 的 **Artifacts** 下载 `repodigest-data`，里面是 `projects.json`。

核心流程不需要任何 Secrets；GitHub 会自动注入只读 `GITHUB_TOKEN`。公开仓库的 Actions 免费额度以 GitHub 当前计费规则为准。

> Actions 只负责生成数据，不会自动向你推送，也不会部署公网面板。

## 自定义

- **项目数量**：改 `config.yaml` 的 `digest.max_items`（默认 10），重新运行 `pipeline run`；
- **类别/星标阈值**：改 `categories.yaml`；
- **AI 摘要**：默认关闭；需要时在 `config.yaml` 设 `ai.enabled: true`，并配置 `AI_API_KEY` / `AI_BASE_URL` / `AI_MODEL`；
- **本地搜索**：面板搜索框会直接调用 GitHub Search API，范围是整个 GitHub，不只是本地快照；
- **双击复制**：双击排名行复制项目 GitHub URL。

## 不包含

- MCP / Agent API；
- Webhook、邮件、推送或通知；
- AI 翻译（摘要保持原文语言）；
- GitHub 标签筛选、标签搜索、显示数量控件；
- VPN、代理、镜像、加速服务或默认加速端点；
- 公网面板、自定义域名、GitHub Pages。

## 项目结构

```text
RePoDigest/
├── .github/workflows/  # PR 测试 + 每日抓取
├── pipeline/           # CLI、GitHub 客户端、过滤、存储、本地面板
├── web/                # 排名表静态资源
├── schemas/            # 配置/输出/AI JSON Schema
├── tests/              # 53 项核心测试
├── data/               # 生成的 JSON/SQLite（示例除外，不入库）
├── config.example.yaml
├── categories.example.yaml
└── docs/               # 架构、配置、合规、测试记录
```

## 开发与测试

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

PR CI 会在 Python 3.11 / 3.12 上执行配置校验、编译、53 项测试、dry-run 和 JS 语法检查。

## 常见问题

**Q：一定要有 GitHub Token 吗？**  
不强制；匿名也能用，但限流更严。Actions 中会自动提供 Token。

**Q：要买服务器或域名吗？**  
不需要。面板只监听 `127.0.0.1`，不对外网开放。

**Q：AI 会花钱吗？**  
示例默认关闭 AI；只有你主动开启并配置自己的 API Key 才会产生服务商费用。

**Q：为什么只有 10 条？**  
`digest.max_items` 默认 10；改大后重新运行即可。

**Q：支持 Windows 吗？**  
支持 Python 3.11+ 的 Windows；命令中的 `cp` 换成 `copy`，激活虚拟环境用 `.venv\Scripts\Activate.ps1`。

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
