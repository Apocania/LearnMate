"""Create a mentor from a trusted server terminal; never accept passwords as flags."""
import argparse
from getpass import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.modules.auth.provisioning import create_mentor


def main() -> int:
  parser = argparse.ArgumentParser(description="创建伴学师账号（需可信服务器终端与数据库权限）")
  parser.add_argument("username")
  args = parser.parse_args()
  if not sys.stdin.isatty():
    print("请在交互式终端执行，密码将隐藏输入。", file=sys.stderr)
    return 1
  try:
    password = getpass("密码：")
    if password != getpass("再次输入密码："):
      print("两次输入的密码不一致。", file=sys.stderr)
      return 1
    with SessionLocal() as db:
      user = create_mentor(db, args.username, password)
      print(f"已创建伴学师账号：{user.username}")
  except ValueError as error:
    print(str(error), file=sys.stderr)
    return 1
  except (EOFError, KeyboardInterrupt):
    print("已取消。", file=sys.stderr)
    return 1
  except Exception:
    print("创建失败，请检查数据库连接及表结构。", file=sys.stderr)
    return 1
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
