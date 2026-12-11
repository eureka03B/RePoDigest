# 第三方组件清单（BOM）v0

| 项目 | 内容 |
|---|---|
| 项目名 | **RePoDigest**（非官方） |
| 文档状态 | 阶段 0 基线；名称与 V1 MCP 范围已确认；版本待锁定，发布前逐项复核 |
| 更新日期 | 2026-12-10 |
| 出口许可证 | **Apache-2.0**（已确认） |
| 分发形态 | **纯源码 + GitHub Actions**；不发布 wheel / Docker / 二进制 |
| V1 范围 | CLI + pipeline + web + **MCP adapter** |
| 机器可读版 | [`bom.yaml`](./bom.yaml) |
| 判断框架 | [`LICENSE_DECISION.md`](./LICENSE_DECISION.md) |

> 本文件是工程合规记录，不构成法律意见。SPDX 标识来自上游公开 LICENSE/包元数据；**发布前必须在锁定版本上复核原始 LICENSE 与 NOTICE**。标记“待复核”的条目不得直接进入发布物。

---

## 0. 结论摘要

1. **核心运行时依赖全部为宽松许可证**：BSD-3-Clause、MIT、Apache-2.0、PSF-2.0；唯一需要特别处理的是传递依赖 `certifi` 的 **MPL-2.0**（文件级 copyleft，未修改时保留许可证即可）。
2. **不引入 GPL/AGPL/LGPL 到核心进程**。`PyGithub`（LGPL-3.0）、`python-telegram-bot`（LGPL-3.0）、`TruffleHog`（AGPL-3.0）均被拒绝，改用更宽松的替代方案。
3. **不分发、不内置、不推荐任何 VPN/代理/镜像/加速服务**。只保留一个默认关闭的 `link_rewrite` 展示链接改写配置契约，且不改变抓取链路。
4. **AI 与 Webhook 都是用户自选的外部服务**，项目不内置默认服务商；只发送最小元数据，AI 失败时降级为规则摘要。
5. **名称与商标仍需初筛**：`RePoDigest` 为自造名，与通用词 “repo” 接近；不使用 GitHub/DeepSeek Logo，README 显著标注“非官方”，避免被误认为官方项目。

---

## 1. 判定口径

### 1.1 使用方式

| 取值 | 含义 | 合规含义 |
|---|---|---|
| `import` | 同进程导入 Python 包 | 可能构成衍生/组合作品，按上游许可证履行义务 |
| `optional-import` | 仅在可选 adapter 中导入，核心不依赖 | 仍需满足许可证；通过依赖分组与进程边界隔离 |
| `network-api` | 通过 HTTPS/JSON 调用外部服务 | 主要受服务条款、限流、数据与商标规则约束 |
| `ci-only` | 只在 CI 中运行，不进入用户运行时 | 不影响出口许可证，但需保留许可证并固定版本 |
| `dev-only` | 仅开发者本地工具 | 同上 |
| `runtime-platform` | 解释器/标准库/数据库等运行平台 | 随用户环境提供，保留原始许可证 |
| `config-interface` | 只定义配置契约，无第三方代码 | 不构成依赖；需做安全与法律边界说明 |
| `inspiration` | 仅借鉴思路，独立实现 | 不复制表达；专利/商标仍需评估 |
| `hosting` | 静态托管服务 | 受平台条款约束，不使用未备案域名 |

### 1.2 版本与核对策略

- 本阶段只给出**约束范围**，不虚构小版本号；实施时生成 `requirements.lock`（含哈希）并锁定。
- CI 使用 Python 3.12；本地开发允许 ≥3.11。
- GitHub Actions 发布时固定到**完整 commit SHA**，不使用漂移的 tag。
- 核对状态：
  - `初步`：依据上游公开 LICENSE/包元数据，仅做 SPDX 级别判断；
  - `待复核`：存在额外条款、版本不确定或需法务判断；
  - `已核对`：已在锁定版本逐文件核对 LICENSE 与 NOTICE（本阶段尚无）。

### 1.3 分发边界

本项目只分发**自己的源代码**，不分发第三方依赖的源码或二进制。用户通过 `pip install -r requirements.txt` 从上游获取依赖；因此不产生“打包第三方代码”的分发义务，但仍需在 `THIRD_PARTY_LICENSES.md` 中保留署名与许可证文本。

> 若未来发布 wheel、Docker 镜像或单文件二进制，必须重新评估：镜像/包内是否包含第三方代码、是否触发 NOTICE、MPL/LGPL/GPL 义务是否变化。

### 1.4 与“复制 / 链接 / 独立服务 / 仅借鉴思路”的对照

| 需求分类 | 本项目对应 | 示例 | 边界 |
|---|---|---|---|
| 复制 | **禁止** | 无 | 不复制第三方代码、配置、README、图片、数据集 |
| 链接/同进程 | `import` | httpx、PyYAML、jsonschema | 保留版权与许可证；MPL 文件不修改 |
| 独立服务 | `network-api` / `subprocess` | GitHub API、AI API、用户自装 CLI | 不打包、不复制；遵守 ToS；GPL 类需法律复核 |
| 仅借鉴思路 | `inspiration` | 分类法、排序规则、UI 布局 | 独立实现，不复制表达、命名与文档 |

---

## 2. 运行时依赖

| 组件 | 计划版本 | SPDX | 用法 | 随项目分发 | 衍生风险 | 义务要点 | 状态 |
|---|---|---|---|---|---|---|---|
| CPython | `>=3.11`（CI 3.12） | PSF-2.0 | 平台 | 否 | 低 | 保留 PSF 许可证 | 初步 |
| httpx | `>=0.27,<1` | BSD-3-Clause | import | 否 | 低 | 版权声明 + LICENSE；不得暗示背书 | 初步 |
| PyYAML | `>=6.0,<7` | MIT | import | 否 | 低 | 版权声明 + LICENSE | 初步 |
| jsonschema | `>=4.22,<5` | MIT | import | 否 | 低 | 版权声明 + LICENSE | 初步 |
| certifi | 随 httpx 锁定 | **MPL-2.0** | import（传递） | 否 | **中** | 保留 LICENSE/版权；修改 certifi 文件须以 MPL-2.0 公开修改 | 初步 |
| 其余传递依赖 | 由 lock 决定 | MIT / BSD-3 / PSF-2.0（预期） | import | 否 | 低 | lock 生成后逐项列入 `THIRD_PARTY_LICENSES.md` | **待复核** |
| SQLite | 随 CPython | Public Domain | 平台 | 否 | 低 | 保留 SQLite 版权声明 | 初步 |

预期传递依赖：`httpcore`、`h11`、`anyio`、`sniffio`、`idna`、`typing-extensions`、`attrs`、`referencing`、`rpds-py`、`jsonschema-specifications`。

**MPL-2.0 处理说明**：`certifi` 作为独立文件使用、不修改，满足 MPL-2.0 的文件级 copyleft；不把其代码复制进本项目源文件。若未来需要 patch certifi，修改文件必须继续以 MPL-2.0 发布，并在 `THIRD_PARTY_LICENSES.md` 中注明。

---

## 3. CI / 构建工具（不分发给最终用户）

| 组件 | 计划版本 | SPDX | 用途 | 备注 | 状态 |
|---|---|---|---|---|---|
| pytest | `>=8,<10` | MIT | 测试 | 仅 CI | 初步 |
| ruff | `>=0.6` | MIT | lint/format | 仅 CI | 初步 |
| mypy | `>=1.10,<2` | MIT | 类型检查 | 仅 CI | 初步 |
| pip-licenses | `>=4` | MIT | 生成依赖许可证清单 | 仅 CI | 初步 |
| cyclonedx-bom | `>=5` | Apache-2.0 | 生成 CycloneDX SBOM | CLI 名 `cyclonedx-py` | 初步 |
| detect-secrets | `>=1.5,<2` | Apache-2.0 | 发布前密钥扫描 | 仅 CI | 初步 |
| gitleaks | `>=8.18` | MIT | 历史提交密钥扫描 | 只用 CLI；若用其 Action 需另核条款 | **待复核** |
| pre-commit | `>=3.7` | MIT | 本地钩子 | 可选 | 初步 |
| 官方 GitHub Actions | checkout v4；setup-python v5；upload-artifact v4；download-artifact v4；configure-pages v5；upload-pages-artifact v3；deploy-pages v4；codeql-action v3 | MIT | CI/Pages/代码扫描 | 实施时核对当前大版本，发布时 pin 完整 SHA | 初步 |

> Actions 的大版本会演进；上表是计划基线，不是长期承诺。发布时逐个核对官方仓库当前推荐版本，并固定到 commit SHA。

---

## 4. 平台与外部服务（非 OSS 许可证）

| 服务 | 许可证/条款 | 用途 | 关键约束 | 状态 |
|---|---|---|---|---|
| GitHub REST / Search API | GitHub API ToS | 项目发现 | 低频、限流、退避、可识别 User-Agent、缓存去重；不批量镜像、不转售、不实质替代 GitHub | **待复核** |
| GitHub Actions | GitHub ToS | 定时任务 | 最小 `permissions`；不记录 Secrets；避免 `pull_request_target` 执行不可信代码 | 初步 |
| GitHub Pages | GitHub Pages Terms | 静态展示 | 默认 `github.io`；不绑定未备案自定义域名；只展示元数据/链接/短摘要 | **待复核** |
| AI 摘要/翻译服务 | 用户选择的服务商条款 | 分类/摘要/翻译 | 不内置默认服务商；只发最小字段；不发送 README 全文/Secrets；可关闭；失败降级 | **待复核** |
| 用户自备 Webhook | 用户自行负责 | 推送 | URL 可能含 token，必须放 Secrets；仅发摘要与链接 | 初步 |

---

## 5. Agent 适配层（V1 含 MCP，独立进程）

| 组件 | SPDX | 方式 | 边界 | 状态 |
|---|---|---|---|---|
| MCP Python SDK | MIT | **V1 范围内**；作为可选 extra 安装 | 独立进程、只读 `data/projects.json`；不访问网络、不读取 Secrets；不与核心共享内部对象 | **待复核**（锁定 SDK 版本/API） |
| DSH 原生插件 SDK/清单规范 | **TBD** | V1 不采用 | **未核对 LICENSE/API 前不引入任何 SDK 代码或类型定义**；通过 MCP 或 CLI 接入 | **待复核** |
| 通用 Agent 契约 | 本项目 Apache-2.0 | CLI + versioned JSON Schema | 任何 Agent 都可调用；不绑定单一生态 | 设计目标 |

> “适配市面上大部分 Agent”采用**最小公共接口**：稳定 CLI、JSON 输出、JSON Schema，以及 V1 的 MCP adapter。MCP 作为独立进程暴露只读工具；DSH 通过 MCP 或 CLI 接入，V1 不写原生插件，也不引入 DSH SDK。

---

## 6. 明确排除的“加速”能力

> 这一项**不是 BOM 依赖**，在 `bom.yaml` 中单列为 `boundary_interfaces`，避免被许可证扫描器误认为第三方组件。

项目只定义以下配置契约，**不包含实现、不提供默认端点、不随项目分发**：

```yaml
# categories.example.yaml 片段（示意，默认关闭）
link_rewrite:
  enabled: false          # 默认关闭
  template: ""            # 例如 "https://<user-supplied-host>/{owner}/{repo}"
  allowed_schemes: ["https"]
```

边界：

- 只改写**页面展示链接**，不改变 GitHub API 抓取链路；
- 不实现代理、隧道、VPN、镜像同步、订阅分发；
- 不内置、不推荐任何具体服务商或订阅链接；
- 不代用户发起连接、不转发凭据、不提供开放重定向/SSRF 能力；
- 用户开启前应自行确认当地法律、服务条款与安全风险。

---

## 7. 拒绝清单与替代方案

| 被拒组件 | 许可证 | 拒绝原因 | 替代 |
|---|---|---|---|
| PyGithub | LGPL-3.0 | Python import 难以满足 LGPL 可替换/重链接要求 | `httpx` + GitHub REST |
| python-telegram-bot | LGPL-3.0 | 首版只需通用 Webhook，收益低 | 直接 HTTPS Bot API（未来可选） |
| TruffleHog | AGPL-3.0 | 强 copyleft + 网络使用条款 | `detect-secrets` + GitHub secret scanning |
| 无 LICENSE 的 Trending 抓取器 | UNLICENSED | 无许可证即保留所有权利 | GitHub Search API + 自建排序 |
| 无 LICENSE 的 awesome 清单 | UNLICENSED/混合 | 清单编排可能受版权保护 | 自建 `categories` 分类法 |
| Stack Overflow 片段 | CC-BY-SA-4.0 | ShareAlike 与 Apache-2.0 分发不兼容 | 独立实现或隔离评估 |
| FastGithub 等加速/代理工具 | 各异 | 项目不提供、不分发、不运营网络通道 | 仅保留用户自备端点配置契约 |

---

## 8. 无许可证组件的处理规则

1. **无 LICENSE = 保留所有权利**：不得复制代码、配置、README、图片、数据集。
2. 只可**链接**到公开仓库，或按对方公开 API 条款调用。
3. 需要借鉴时，基于功能需求做 clean-room 实现，并记录来源与日期。
4. AI 生成代码若与上游代码高度相似，按疑似复制处理：重写、留痕、复核。
5. 不把第三方 README 全文喂给 AI；只发送截断的描述/主题等最小字段。
6. 具体仓库必须逐个查看 `LICENSE`；在未核实前**不点名指控**某个仓库“无许可证”，避免错误指控与名誉风险。上表只列类型，不列未经核实的仓库名。

---

## 9. 密钥清单（只列名称，不含值）

| 名称 | 用途 | 存放 | 范围/备注 |
|---|---|---|---|
| `GITHUB_TOKEN` | GitHub API / Pages | Actions 自动注入 | 默认 `contents: read`；部署 job 才加 `pages: write`、`id-token: write`；不用 PAT |
| `AI_API_KEY` | AI 摘要/翻译 | GitHub Secrets | 可选；未配置则关闭 AI |
| `AI_BASE_URL` / `AI_MODEL` | AI 端点与模型 | Repository Variables | 非密钥，但避免写入内网地址 |
| `WEBHOOK_URL` | 推送 | GitHub Secrets | URL 可能含 token，按密钥处理 |
| `WEBHOOK_HMAC_SECRET` | 可选签名 | GitHub Secrets | 若启用签名则必填 |
| `TZ` | 时区 | Repository Variable | 默认 `Asia/Shanghai`；仅影响展示 |

规则：`.env.example` 只放占位符；`.env` 入 `.gitignore`；日志与异常信息不得打印密钥；发布前扫描当前文件与全部历史提交。

---

## 10. 发布前门禁

- [x] 出口许可证确定为 Apache-2.0
- [x] 分发形态确定为纯源码 + Actions
- [x] 核心不引入 GPL/AGPL/LGPL
- [x] 不包含 VPN/代理/镜像/加速服务代码或默认端点
- [ ] 生成并审计 `requirements.lock`（含哈希）
- [ ] 逐项复核锁定版本的 LICENSE/NOTICE（尤其 certifi/MPL-2.0）
- [ ] 生成 `THIRD_PARTY_LICENSES.md` 与 CycloneDX SBOM
- [ ] 扫描当前文件 + 全部历史提交中的密钥
- [ ] 检查 40+ 字符 token、URL 中的凭据、日志输出
- [ ] 商标/名称人工复核（DSH、GitHub、DeepSeek）
- [ ] 核对 GitHub API/Pages ToS 与 AI 服务商条款
- [ ] 中国大陆法规人工复核（网络安全法/数据安全法/PIPL/著作权法）
- [ ] README 放置 8 条必备声明与非官方标识

---

## 11. 待人工核对

| 事项 | 为什么重要 | 责任方 |
|---|---|---|
| 项目名/商标 | “DSH + GitHub”可能被误认为官方关联 | 人工/法务 |
| DSH 插件 SDK 许可证 | 决定 adapter 能否 import SDK | 工程/法务 |
| MCP SDK 版本与许可证 | V1 可选安装 adapter 的依赖边界 | 工程 |
| gitleaks-action 组织条款 | Action 包装层可能与 MIT CLI 不同 | 工程 |
| AI 服务商条款/数据跨境 | 影响用户数据与合规声明 | 法务 |
| GitHub 元数据缓存/展示边界 | 避免实质替代或批量再分发 | 法务 |

> 对不确定的许可证或法律问题，一律标注“需人工核对原始 LICENSE/条款”，不臆断。
