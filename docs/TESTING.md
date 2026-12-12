# 测试记录

> 范围：RePoDigest 核心链路（GitHub 发现、规则过滤、topics 分类、SQLite/JSON 去重、AI 可选摘要、本地面板）。
> v0.5 已移除 MCP、Webhook 与推送；项目为**非官方**工具，测试记录不构成法律意见。

## 测试环境

| 项 | 值 |
|---|---|
| 日期 | 2026-12-13 |
| conda env | `alpha` |
| Python | 3.12.16 |
| RePoDigest | 0.5.0（editable） |
| httpx | 0.29.0 |
| PyYAML | 6.0.4 |
| jsonschema | 4.26.0 |

测试使用 conda `alpha`，没有修改系统 Python。

## 1. 核心单元/端到端测试

```bash
conda run -n alpha python -m unittest \
  tests.test_examples tests.test_filters tests.test_github \
  tests.test_runner tests.test_store tests.test_ai \
  tests.test_classify tests.test_serve -v
```

结果：**57 项通过**。

覆盖：

- GitHub Search 客户端：200/422/429/500、`Retry-After`、分页、字段解析、无 Token 请求；
- 规则过滤：星标、时间、归档、fork、owner/repo blocklist；
- GitHub topics 分类：最强 topic 命中、无命中回落、平局优先搜索类别；
- SQLite 去重、运行记录、JSON 合并与原子写入；
- AI：正常输出、HTTP 503、非 JSON、Schema 不合法、未知类别、`max_candidates` 上限、逐条降级；
- 已移除 AI 翻译：翻译字段会被 Schema 拒绝；
- 本地面板：首页/API、全站搜索端点、loopback 绑定、路径穿越 404、缺失快照空状态；
- runner：两轮运行 SQLite 去重、dry-run 不访问网络。

完整套件即 57 项（MCP 测试已随功能移除）。

## 2. 真实 GitHub 运行

默认 5 个类别、真实 GitHub Search：

```text
discovered=123 accepted=123 selected=42
ai_attempted=0 ai_ok=0
errors=[]
```

`data/projects.json` 与 `web/data/projects.json` 各 42 条；旧 `summary_zh` / `translated` 字段已被清理。

使用 `nclear-stem/git-sync-tui` 作为单仓库 fixture 时：

```text
repo:nclear-stem/git-sync-tui
discovered=1 accepted=1 selected=1
SQLite repos=1 runs=2
```

## 3. 面板验证

- 首页 HTTP 200；
- `/api/projects` 返回 42 条；
- `/api/search?q=langchain&limit=2` 返回 GitHub 实时结果；
- 路径穿越 `/../../etc/passwd` 返回 404；
- CSP / X-Frame-Options / Cache-Control 已设置；
- `node --check web/app.js` 通过；
- 排名表、`#topic` 标签、数量输入与 localStorage 设置已接入。

浏览器视觉与双击复制交互未做无头浏览器截图验证；需人工打开本地 URL 确认。

## 4. `git-sync-tui` 自身测试

```bash
cd ~/git-sync-tui
conda run -n alpha python -B -m unittest discover -s . -v
```

结果：**4 项通过**，覆盖 gh/remote 解析、CLI flags、运行目录解析、FETCH/PUSH/渲染。

测试后该仓库工作区保持干净。

## 5. 未覆盖项

- 真实 AI 厂商调用：未完成（无有效 Key）；
- 浏览器端排名表/标签搜索/双击复制的视觉与交互：需人工打开 URL；
- GitHub Actions PR 检查：由本仓库 CI 执行 57 项核心测试；
- 历史提交完整密钥扫描：待发布门禁。

## 6. 合规边界

- 只调用 GitHub 公开仓库元数据，低频、单仓库查询；
- 未调用 AI 厂商、未发送 Webhook、未运行 MCP/Agent API；
- 未输出或提交任何 GitHub token；
- 测试只在临时目录写入 SQLite/JSON，未修改 `git-sync-tui`；
- 项目代码与文档仍以 Apache-2.0 发布；第三方声明见 `THIRD_PARTY_LICENSES.md`。
