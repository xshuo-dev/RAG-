"""压测清理脚本：默认只读、显式 apply 才删除。"""
import sqlite3

from loadtest.cleanup import cleanup_loadtest_accounts


def _db(tmp_path):
    path = tmp_path / "cleanup.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT);
        CREATE TABLE conversations (id INTEGER PRIMARY KEY, user_id INTEGER);
        CREATE TABLE messages (id INTEGER PRIMARY KEY, conversation_id INTEGER);
        INSERT INTO users VALUES (1, 'loadtest_001'), (2, 'real_user');
        INSERT INTO conversations VALUES (10, 1), (11, 2);
        INSERT INTO messages VALUES (100, 10), (101, 10), (102, 11);
        """
    )
    return conn


def test_cleanup_dry_run_does_not_mutate(tmp_path):
    conn = _db(tmp_path)
    summary = cleanup_loadtest_accounts(conn)
    assert summary == {"users": 1, "conversations": 1, "messages": 2}
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
    conn.close()


def test_cleanup_apply_only_removes_loadtest_data(tmp_path):
    conn = _db(tmp_path)
    cleanup_loadtest_accounts(conn, apply=True)
    assert conn.execute("SELECT username FROM users").fetchall() == [("real_user",)]
    assert conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
    conn.close()
