# Chat 会话创建功能修复验证

日期：2026-12-02
分支：`fix/v2-provider-no-credit-mode`

## 现象

Chat 页面“新建对话”点击后界面无变化，会话列表仍显示“暂无会话”，用户判断“没有会话功能”。

## 根因

- 原实现中“新建对话”只清空当前界面状态，不调用任何后端接口。
- 后端只有会话查询/消息查询/删除接口，没有显式创建会话接口。
- 会话仅在首次发送消息时惰性创建；若用户只点“新建对话”，不会产生任何会话记录。
- 消息发送失败时前端不会刷新会话列表，即使后端已建会话也看不到。

## 修改

| 文件 | 内容 |
|---|---|
| `backend/app/schemas/chat.py` | 新增 `ConversationCreate` 请求模型 |
| `backend/app/api/chat.py` | 新增 `POST /api/conversations`；首条消息到达时把“新对话”标题更新为问题摘要 |
| `frontend/src/api/chat.js` | 新增 `createConversation()` |
| `frontend/src/views/ChatView.vue` | “新建对话”立即创建并选中会话；删除当前会话只清空界面；发送结束后无论成功失败都刷新会话列表 |
| `backend/tests/test_api_contract.py` | 新增创建会话、未授权拦截、首条消息命名会话三项契约测试 |

## 验证结果

| 检查项 | 结果 | 证据 |
|---|---|---|
| 未登录创建会话 | PASS | `POST /api/conversations` 返回 401 |
| 登录后点击“新建对话” | PASS | 会话数 8 → 9，新会话标题“新对话”，自动选中 |
| 刷新页面后会话仍在 | PASS | 刷新后会话数仍为 9 |
| 浏览器控制台 | PASS | 无 JavaScript 错误 |
| 后端契约测试 | PASS | `pytest tests/test_api_contract.py`：14 passed |
| 后端全量测试 | PASS | 221 项收集，全量运行 exit 0 |
| Ruff | PASS | All checks passed |
| 前端 lint / Vitest / Build | PASS | lint 通过，6 passed，build 成功 |

验证完成后已删除测试用空会话，未改动任何历史会话、知识库或向量数据。
