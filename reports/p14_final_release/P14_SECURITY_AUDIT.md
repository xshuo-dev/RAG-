# P14 安全审计

- 时间：2026-12-01
- 分支：`release/v2-final-acceptance`
- 状态：PASS

## 一、审计项

| 检查项 | 结果 | 证据 | 结论 |
| --- | --- | --- | --- |
| API Key 泄露 | 版本库 0 命中；日志扫描 0 命中 | `git grep`、容器日志 | PASS |
| JWT 认证 | 受保护接口无 token → 401 | 历史安全验收 | PASS |
| CORS | 白名单（localhost:5173 等），`CORSMiddleware` 配置 | `config.py`/`main.py` | PASS |
| 上传文件安全 | `.exe` 上传 → 400；扩展名白名单 | 历史安全验收 | PASS |
| 路径穿越 | `../../../etc/passwd.txt` → 保存为 `passwd.txt`（basename 防穿越） | 历史安全验收 | PASS |
| SQL 注入 | SQLAlchemy ORM 参数化查询 | 代码审计 | PASS |
| XSS | 前端文本插值为主 + `X-Content-Type-Options=nosniff` | 代码审计 + 安全头 | PASS |
| 权限控制 | 普通用户越权访问 admin 知识库/备份 → 403 | 历史安全验收 | PASS |
| Rate Limit | upload/retrieval/question 限流生效 | 历史安全验收 | PASS |
| 日志敏感信息 | Authorization/API Key/Token 脱敏，扫描 0 命中 | 容器日志扫描 | PASS |
| 安全响应头 | nosniff / X-Frame-Options=DENY / Referrer-Policy / X-XSS-Protection | `security_headers.py` | PASS |
| Docker 配置 | 密钥经 env_file 注入，不写入 compose；健康检查配置 | `docker-compose.yml` | PASS |

## 二、数据与密钥

- `.env` 被 gitignore 排除；受跟踪文件无数据库/Milvus/密钥。
- P11 恢复事务不破坏数据，失败可回滚，避免越权/误操作导致的数据损坏。

## 三、未做的破坏性测试

- 未对外部生产服务执行破坏性安全测试；未执行 `down -v`、删除卷等。

## 四、结论

认证、隔离、上传、路径穿越、注入、XSS、限流、日志脱敏、安全头、Docker 配置全部通过，无密钥泄露。**PASS**。
