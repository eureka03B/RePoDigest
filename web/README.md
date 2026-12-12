# 本地面板

`web/` 是 `python -m pipeline serve` 使用的静态资源：

- `index.html`：排名表、GitHub topics 标签栏、搜索框；
- `app.js`：读取 `/api/projects` 展示精选排名；搜索框调用 `/api/search` 查询 GitHub 全站；双击排名行复制项目 URL；
- `styles.css`：响应式深色排名表样式。

精选按“排名 / 项目名称 / 项目简介与功能”竖向展示；分类使用 GitHub repository topics，以 `#topic` 标签形式筛选。

运行：

```bash
python -m pipeline serve --config config.yaml --json
```

`--json` 会在 stdout 输出一行：

```json
{"url": "http://127.0.0.1:54321/", "host": "127.0.0.1", "port": 54321}
```

边界：

- 只绑定 loopback，不监听 `0.0.0.0`；
- 精选只读本地 `projects.json`，无写入接口；
- 全站搜索使用服务进程的 `GITHUB_TOKEN`（可选）；
- 不代理 GitHub、不提供加速、不加载第三方统计/广告脚本；
- 不部署 GitHub Pages，不绑定自定义域名。
