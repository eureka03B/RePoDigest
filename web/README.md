# Web 展示（阶段 4）

静态页面读取 `data/projects.json`，支持按类别、星标筛选与排序。计划使用原生 HTML/CSS/JS，不引入前端框架。

边界：

- 只展示项目元数据、GitHub 原始链接与 AI 短摘要；
- 不代理 GitHub 页面、不嵌入第三方加速服务；
- 可选 `link_rewrite` 仅改写展示链接，默认关闭，不改变抓取链路；
- 部署优先 GitHub Pages 默认 `github.io` 域名，不绑定未备案自定义域名。

实现与部署说明将在阶段 4 落地。
