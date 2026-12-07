import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL: 
    raise RuntimeError("chưa đặt database trong url backend")

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(
    DATABASE_URL,
    pool_size=3,
    max_overflow=2,
    pool_pre_ping=True,                       # thử kết nối trước khi giao, bỏ kết nối chết (Neon hay đóng)
    connect_args={"prepare_threshold": None}, # tránh lỗi prepared statement qua PgBouncer của Neon
)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db      # đưa session cho endpoint dùng
    finally:
        db.close()    