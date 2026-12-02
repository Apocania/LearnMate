from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
  pass


engine_options = {"pool_timeout": 10, "connect_args": {"connect_timeout": 5}} if settings.database_url.startswith("postgresql") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
  db = SessionLocal()
  try:
    yield db
  finally:
    db.close()

