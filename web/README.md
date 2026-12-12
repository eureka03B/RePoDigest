# 本地面板

`web/` 是 `python -m pipeline serve` 使用的静态资源：

- `index.html`：页面结构；
- `app.js`：读取 `/api/projects`，按类别/最低 Stars/搜索/排序过滤；
- `styles.css`：响应式深色样式。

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
- 只读本地 `projects.json`，无写入接口；
- 不代理 GitHub、不提供加速、不加载第三方统计/广告脚本；
- 不部署 GitHub Pages，不绑定自定义域名。
