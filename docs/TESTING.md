# 第一波测试记录

> 范围：RePoDigest 核心链路（GitHub 发现、规则过滤、AI 可选增强、SQLite/JSON 去重、Webhook 单元行为）。
> 明确排除：MCP / Agent API。项目为**非官方**工具，测试记录不构成法律意见。

## 测试环境

| 项 | 值 |
|---|---|
| 日期 | 2026-12-12 |
| conda env | `alpha` |
| Python | 3.12.16 |
| RePoDigest | 0.4.0（editable） |
| httpx | 0.29.0 |
| PyYAML | 6.0.4 |
| jsonschema | 4.26.0 |

测试使用 conda `alpha`，没有修改系统 Python。

## 1. 核心单元/端到端测试（跳过 MCP）

```bash
conda run -n alpha python -m unittest \
  tests.test_examples tests.test_filters tests.test_github \
  tests.test_notify tests.test_runner tests.test_store tests.test_ai   tests.test_serve -v
```

结果：**66 项通过**。

覆盖：

- GitHub Search 客户端：200/422/429/500、`Retry-After`、分页、字段解析、无 Token 请求；
- 规则过滤：星标、时间、归档、fork、owner/repo blocklist；
- 规则评分与摘要回退；
- SQLite 去重、`notified_at`、运行记录、JSON 合并与原子写入；
- Webhook：HMAC、429/5xx 重试、URL 不泄漏；
- AI：正常输出、翻译关闭、HTTP 503、非 JSON、Schema 不合法、未知类别、翻译开关不一致、`max_candidates` 上限、逐条降级；
- runner：首次推送、二次运行去重、dry-run 不访问网络；
- 本地面板：只读首页/API、GitHub 全站搜索端点、loopback 绑定、路径穿越 404、缺失快照空状态；
- GitHub topics 分类：最强 topic 命中、无命中回落、平局优先搜索类别。

完整套件共 73 项；本次按需求跳过 `tests/test_mcp_store.py` 的 7 项 MCP 测试。

## 2. 真实 GitHub 仓库集成

使用公开仓库 `nclear-stem/git-sync-tui` 作为 fixture，查询：

```text
repo:nclear-stem/git-sync-tui
```

两轮运行结果：

```text
discovered=1 accepted=1 selected=1
webhook=skipped_no_url
ai_attempted=0 ai_ok=0
JSON items=1
SQLite repos=1 runs=2
```

验证通过：

- 真实 GitHub Search API（通过 `gh auth token` 提供的只读公开元数据）；
- 星标/时间过滤（fixture 0 stars，测试阈值设为 0）；
- `link_rewrite` 仅展示链接改写；
- 两轮运行后 SQLite 仍只有 1 个 repo，JSON 只有 1 条；
- `projects.schema.json` 校验通过；
- 未配置 `WEBHOOK_URL` 时安全跳过推送；
- 仓库无 description 时摘要回退为 `No description provided.`。

## 3. `git-sync-tui` 自身测试

```bash
cd ~/git-sync-tui
conda run -n alpha python -B -m unittest discover -s . -v
```

结果：**4 项通过**，覆盖 gh/remote 解析、CLI flags、运行目录解析、FETCH/PUSH/渲染。

测试后该仓库工作区保持干净。

## 4. 未覆盖项

- **MCP / Agent API**：按需求跳过，未安装 `.[mcp]`，未运行 `pipeline mcp`；CI 第一波也暂停了 MCP/Agent API 检查；
- **真实 Webhook 投递**：没有可用的 HTTPS 端点，HMAC/重试由 MockTransport 单元测试覆盖；
- **真实 AI 厂商调用**：未完成；尝试的凭据被 DeepSeek 官方端点以 401 拒绝，未发送生成请求/未产生 token，Key 未写入仓库。AI 逻辑由 MockTransport 与 runner 降级测试覆盖；
- **GitHub Actions PR 检查**：由本仓库 CI 执行 66 项核心测试，结果见 PR 页面；MCP/Agent API 检查暂停；
- **历史提交密钥扫描**：初始提交前做了当前文件扫描；完整历史扫描待发布门禁。

## 5. 已知环境注意

- alpha 初始 `pip install -e .` 在 `rpds-py` 依赖解析上回退；先单独安装 `jsonschema>=4.22`（4.26.0），再 editable 安装即成功。这是 pip resolver 环境问题，不是测试失败。
- 本地 `git-sync-tui` 实际路径为 `~/git-sync-tui`，不是 `~/github_sync/git-sync-tui`。

## 6. 合规边界

- 只调用 GitHub 公开仓库元数据，低频、单仓库查询；
- 未发送 Webhook，未调用 AI 厂商，未运行 Agent API；
- 未输出或提交任何 GitHub token；
- 测试只在临时目录写入 SQLite/JSON，未修改 `git-sync-tui`；
- 项目代码与文档仍以 Apache-2.0 发布；第三方声明见 `THIRD_PARTY_LICENSES.md`。
