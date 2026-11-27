# -*- coding: utf-8 -*-
"""安全清理 loadtest_ 账号及其会话/消息。

默认只预览（dry-run）。真实删除必须显式传 --db 与 --apply。
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

PREFIX = "loadtest_%"


def cleanup_loadtest_accounts(conn: sqlite3.Connection, *, apply: bool = False) -> dict[str, int]:
    """删除压测账号、会话、消息；返回各表影响行数。"""
    ids = [row[0] for row in conn.execute("SELECT id FROM users WHERE username LIKE ?", (PREFIX,))]
    conv_ids: list[int] = []
    if ids:
        placeholders = ",".join("?" for _ in ids)
        conv_ids = [
            row[0]
            for row in conn.execute(
                f"SELECT id FROM conversations WHERE user_id IN ({placeholders})",
                ids,
            )
        ]
    summary = {"users": len(ids), "conversations": len(conv_ids), "messages": 0}
    if conv_ids:
        placeholders = ",".join("?" for _ in conv_ids)
        summary["messages"] = int(
            conn.execute(
                f"SELECT COUNT(*) FROM messages WHERE conversation_id IN ({placeholders})",
                conv_ids,
            ).fetchone()[0]
        )
    if not apply or not ids:
        return summary

    if conv_ids:
        placeholders = ",".join("?" for _ in conv_ids)
        conn.execute(f"DELETE FROM messages WHERE conversation_id IN ({placeholders})", conv_ids)
        conn.execute(f"DELETE FROM conversations WHERE id IN ({placeholders})", conv_ids)
    placeholders = ",".join("?" for _ in ids)
    conn.execute(f"DELETE FROM users WHERE id IN ({placeholders})", ids)
    conn.commit()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="清理 loadtest_ 压测数据")
    parser.add_argument("--db", required=True, help="显式 SQLite 数据库路径")
    parser.add_argument("--apply", action="store_true", help="执行删除；缺省仅预览")
    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    if not db_path.is_file():
        parser.error(f"数据库不存在：{db_path}")
    conn = sqlite3.connect(db_path)
    try:
        summary = cleanup_loadtest_accounts(conn, apply=args.apply)
    finally:
        conn.close()
    action = "已删除" if args.apply else "将删除（dry-run）"
    print(f"{action}: 用户 {summary['users']}, 会话 {summary['conversations']}, 消息 {summary['messages']}")
    if not args.apply:
        print("添加 --apply 才会真正删除。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
