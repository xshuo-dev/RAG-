# npm 依赖安全审计报告（RCF-05）

- 项目：RAG Studio V2 / `frontend`
- 执行时间：2026-12-02
- 结论：**PASS**

## 1. Registry 检查

- 本机默认 registry：`https://registry.npmmirror.com`
- 该镜像的 audit endpoint 返回 404，无法用于漏洞审计。
- 本轮改用官方 `https://registry.npmjs.org` 执行 `npm audit --json`，未修改项目锁文件的 registry 来源。

## 2. 发现的问题

| 包 | 版本 | 等级 | 漏洞 | 影响 |
| --- | --- | --- | --- | --- |
| `cross-spawn` | 7.0.6 | critical | GHSA-ghv9-86vm-4v8m（Windows 批处理命令注入，CWE-78） | 经 `eslint` 间接依赖进入开发依赖链 |

证据：`reports/rc_final/evidence/npm_audit_official.json`。

## 3. 修复

- 执行 `npm audit fix`，将 `cross-spawn` 从 `7.0.6` 升级到 `7.1.2`。
- 未做全量依赖升级，未替换锁文件来源，未使用第三方补丁。
- `package-lock.json` 仅更新该依赖及其 integrity/resolved 信息。

## 4. 修复后结果

| 指标 | 数值 |
| --- | --- |
| info | 0 |
| low | 0 |
| moderate | 0 |
| high | 0 |
| critical | 0 |
| total | 0 |

证据：`reports/rc_final/evidence/npm_audit_after_fix.json`。

## 5. 回归

修复后重新执行：

- ESLint：PASS
- Vitest：PASS
- Vite production build：PASS

具体命令与结果见 `FRONTEND_E2E_REPORT.md`。

## 6. 状态

| 项目 | 状态 |
| --- | --- |
| 官方 registry 审计 | PASS |
| 高危漏洞修复 | PASS |
| 依赖锁完整性 | PASS |
| 前端回归 | PASS |
