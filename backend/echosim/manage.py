"""Operator-only account provisioning, using an interactive password or standard input."""
import argparse
import getpass
import sqlite3
import sys

from .access import provision_user
from .db import database_path, initialize


def main():
    parser = argparse.ArgumentParser(description="EchoSim 账号管理")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user")
    create.add_argument("--username", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--role", choices=("analyst", "reviewer"), required=True)
    create.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    password = sys.stdin.readline().rstrip("\r\n") if args.password_stdin else getpass.getpass("密码（至少 10 个字符）：")
    path = database_path()
    initialize(path)
    try:
        user_id = provision_user(path, args.username, args.display_name, args.role, password)
    except (ValueError, sqlite3.IntegrityError) as exc:
        parser.exit(1, "创建失败，账号已存在或输入不符合要求：" + str(exc) + "\n")
    print(f"已创建 {args.username} ({args.role}) · {user_id}")


if __name__ == "__main__":
    main()
