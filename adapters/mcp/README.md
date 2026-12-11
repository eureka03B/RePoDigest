# MCP Adapter (V1)

RePoDigest 的 MCP adapter 是一个**独立、只读、本地 stdio** 进程，用最小公共接口把 `data/projects.json` 暴露给支持 Model Context Protocol 的 Agent。

## 工具

| 工具 | 参数 | 返回 |
|---|---|---|
| `search_projects` | `query`, `category`, `min_stars`, `limit` | 过滤并排序后的项目列表 |
| `get_project` | `full_name`（`owner/repo`） | 单个项目或 `found: false` |
| `get_digest` | `limit` | 最新快照的 Top N |

## 运行

```bash
pip install -e ".[mcp]"
python -m pipeline mcp --config config.yaml   # 读取 mcp.enabled / mcp.projects_json
# 或直接运行：
python -m adapters.mcp
```

MCP 客户端配置示例（路径按需替换）：

```json
{
  "mcpServers": {
    "repodigest": {
      "command": "python",
      "args": ["-m", "adapters.mcp"],
      "env": {
        "REPODIGEST_PROJECTS_JSON": "/absolute/path/to/RePoDigest/data/projects.json"
      }
    }
  }
}
```

## 安全边界

- **只读**：没有写入、删除、推送、抓取工具；
- **不访问网络**：只读本地 JSON；
- **不读取 Secrets**：不读取 `GITHUB_TOKEN` / `AI_API_KEY` / Webhook；
- **不做代理/加速**：不建立隧道、不转发请求、不做开放重定向；
- 数据不存在时返回空快照，不自动创建或下载数据；
- 工具返回内容来自本地快照，Agent 仍应把第三方描述视为不可信输入。

## 依赖

MCP Python SDK（MIT）通过可选 extra 安装；核心 CLI 不依赖它。SDK 版本在 `pyproject.toml` 中约束，发布时由 lockfile 锁定。
