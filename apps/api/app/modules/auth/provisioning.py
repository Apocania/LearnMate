"""Account provisioning for trusted server-side administration, not public routes."""
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import USERNAME_PATTERN


def create_mentor(db: Session, username: str, password: str) -> User:
  normalized = username.strip().lower()
  if not USERNAME_PATTERN.fullmatch(normalized):
    raise ValueError("用户名需为 3-32 位英文、数字或下划线")
  if not 6 <= len(password) <= 128:
    raise ValueError("密码长度需为 6-128 位")
  repository = AuthRepository(db)
  if repository.get_by_username(normalized) is not None:
    raise ValueError("用户名已存在；此命令不会覆盖账号或更改已有角色")
  try:
    return repository.create_user(normalized, get_password_hash(password), "mentor")
  except IntegrityError:
    db.rollback()
    raise ValueError("账号创建冲突，请检查用户名是否已被使用") from None
