# Third-Party Licenses — DRAFT

> **DRAFT / 非最终分发文件。** 本文件尚未包含完整许可证文本与全部传递依赖，发布前必须由 `requirements.lock` 生成并人工复核。当前阶段不分发 wheel/Docker/二进制，仅分发本项目源码。

## 直接运行时依赖

| 组件 | 计划版本 | 许可证 | 使用方式 | 备注 |
|---|---|---|---|---|
| CPython | `>=3.11` | PSF-2.0 | 运行时 | 随用户环境提供 |
| httpx | `>=0.27,<1` | BSD-3-Clause | import | 保留版权与许可证 |
| PyYAML | `>=6.0,<7` | MIT | import | 保留版权与许可证 |
| jsonschema | `>=4.22,<5` | MIT | import | 保留版权与许可证 |
| certifi | 随 httpx 锁定 | **MPL-2.0** | import（传递） | 未修改；修改文件须以 MPL-2.0 公开 |
| mcp | `>=1.0,<2`（可选） | MIT（待锁定版本复核） | optional-import | V1 MCP adapter；独立进程；其传递依赖待 lock 展开 |

## 构建 / CI（不随用户运行时分发）

| 组件 | 许可证 | 用途 |
|---|---|---|
| pytest | MIT | 测试 |
| ruff | MIT | lint/format |
| mypy | MIT | 类型检查 |
| pip-licenses | MIT | 许可证清单 |
| cyclonedx-bom | Apache-2.0 | SBOM |
| detect-secrets | Apache-2.0 | 密钥扫描 |
| gitleaks (CLI) | MIT | 历史提交扫描（若启用，需另核 Action 条款） |
| 官方 GitHub Actions | MIT | CI（发布时 pin SHA） |

## 待补齐

- [ ] 由 `requirements.lock` 展开全部传递依赖；
- [ ] 附上每个组件的完整 LICENSE 文本与版权行；
- [ ] 人工复核 `certifi`（MPL-2.0）与任何 Apache-2.0 NOTICE；
- [ ] 生成 CycloneDX SBOM；
- [ ] 由维护者在发布前签署复核记录。

> 本文件是工程合规草稿，不构成法律意见。完整许可证文本以各上游仓库在锁定版本的 LICENSE 为准。
