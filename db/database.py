"""
Database connection and session for DriveForge.
"""
import logging
import os
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from db.models import Base

logger = logging.getLogger("driveforge.database")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://driveforge:driveforge@localhost:5432/driveforge",
)

# 隐藏密码的URL用于日志
_safe_url = DATABASE_URL
if "@" in DATABASE_URL:
    # postgresql://user:pass@host:port/db -> postgresql://user:****@host:port/db
    parts = DATABASE_URL.split("@")
    prefix = parts[0]
    if ":" in prefix:
        proto_user = prefix.rsplit(":", 1)[0]
        _safe_url = f"{proto_user}:****@{parts[1]}"

logger.info(f"Database URL: {_safe_url}")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create all tables. Use Alembic in production for migrations."""
    logger.info("Initializing database tables...")
    start = time.time()
    try:
        Base.metadata.create_all(bind=engine)
        elapsed = time.time() - start
        logger.info(f"Database tables created/verified in {elapsed:.2f}s")

        # 场景库：为已有表添加 category / tags 列（若不存在）
        with engine.connect() as conn:
            for col, typ in [("category", "VARCHAR(64)"), ("tags", "JSON")]:
                try:
                    if "postgresql" in DATABASE_URL:
                        conn.execute(text(f"ALTER TABLE scenes ADD COLUMN IF NOT EXISTS {col} {typ}"))
                    elif "sqlite" in DATABASE_URL:
                        # SQLite 无 IF NOT EXISTS for column，忽略错误
                        conn.execute(text(f"ALTER TABLE scenes ADD COLUMN {col} {typ}"))
                except Exception as e:
                    if "already exists" not in str(e).lower() and "duplicate" not in str(e).lower():
                        logger.debug(f"Scenes column {col}: {e}")
            conn.commit()
        
        # 测试连接并获取表信息
        with engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public'"))
            count = result.scalar()
            logger.info(f"Database connected, {count} tables in public schema")
    except Exception as e:
        logger.error(f"Database initialization failed: {type(e).__name__}: {e}")
        raise


def get_db():
    logger.debug("Creating database session")
    db = SessionLocal()
    try:
        yield db
    except Exception as e:
        logger.error(f"Database session error: {type(e).__name__}: {e}")
        raise
    finally:
        logger.debug("Closing database session")
        db.close()
