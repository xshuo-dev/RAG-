"""RAG Studio 运维 CLI：管理员轮换等显式操作。"""
from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

from app.core.bootstrap import rotate_admin_password
from app.core.config import settings
from app.core.database import SessionLocal, init_db


def _rotate(args: argparse.Namespace) -> int:
    init_db()
    password = args.password
    if args.generate and password:
        print("--password 与 --generate 不能同时使用", file=sys.stderr)
        return 2
    if args.generate:
        password = secrets.token_urlsafe(24)
    if not password:
        password = getpass.getpass("New administrator password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("口令不一致", file=sys.stderr)
            return 2
    with SessionLocal() as db:
        rotate_admin_password(db, args.username, password)
    if args.generate:
        out = Path(args.output) if args.output else Path(settings.bootstrap_admin_abs)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(f"username={args.username}\npassword={password}\n", encoding="utf-8")
        print(f"管理员口令已轮换，一次性口令写入 {out}")
    else:
        print("管理员口令已轮换")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    rotate = sub.add_parser("rotate-admin", help="轮换管理员口令")
    rotate.add_argument("--username", default=settings.admin_username)
    rotate.add_argument("--password", help="不推荐：明文参数可能进入 shell 历史")
    rotate.add_argument("--generate", action="store_true", help="生成随机口令并写入文件")
    rotate.add_argument("--output", help="随机口令输出文件")
    rotate.set_defaults(func=_rotate)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
