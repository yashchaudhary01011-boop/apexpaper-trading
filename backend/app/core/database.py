from typing import AsyncGenerator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from app.core.config import get_settings

settings = get_settings()

db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

is_sqlite = db_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs = (
    {"connect_args": connect_args}
    if is_sqlite
    else {
        "connect_args": connect_args,
        "pool_pre_ping": True,
        "pool_size": 10,
        "max_overflow": 20,
        "pool_recycle": 1800,
    }
)

engine = create_async_engine(
    db_url,
    echo=False,
    future=True,
    **engine_kwargs,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if settings.DATABASE_URL.startswith("sqlite"):
            res = await conn.execute(text("PRAGMA table_info(orders)"))
            cols = {row[1] for row in res.fetchall()}
            if "is_triggered" not in cols:
                await conn.execute(
                    text("ALTER TABLE orders ADD COLUMN is_triggered BOOLEAN DEFAULT 0")
                )
            cfg_res = await conn.execute(text("PRAGMA table_info(simulator_configs)"))
            cfg_cols = {row[1] for row in cfg_res.fetchall()}
            if "mcx_premium_pct" not in cfg_cols:
                await conn.execute(
                    text("ALTER TABLE simulator_configs ADD COLUMN mcx_premium_pct FLOAT DEFAULT 15.3")
                )
            u_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(users)"))).fetchall()}
            if "role" not in u_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(16) DEFAULT 'USER'"))
                await conn.execute(text("UPDATE users SET role = 'ADMIN' WHERE is_admin = 1"))
            if "beta_status" not in u_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN beta_status VARCHAR(16) DEFAULT 'APPROVED'"))
            pe_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(beta_product_events)"))).fetchall()}
            if pe_cols and "object_id" not in pe_cols:
                await conn.execute(text("ALTER TABLE beta_product_events ADD COLUMN object_id VARCHAR(64)"))
            fb_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(beta_feedback)"))).fetchall()}
            if fb_cols and "status" not in fb_cols:
                await conn.execute(text("ALTER TABLE beta_feedback ADD COLUMN status VARCHAR(16) DEFAULT 'OPEN'"))
        else:
            # PostgreSQL safe idempotent column migrations
            for stmt in (
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(16) DEFAULT 'USER'",
                "UPDATE users SET role = 'ADMIN' WHERE is_admin = TRUE AND (role IS NULL OR role = 'USER')",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS beta_status VARCHAR(16) DEFAULT 'APPROVED'",
                "ALTER TABLE beta_product_events ADD COLUMN IF NOT EXISTS object_id VARCHAR(64)",
                "ALTER TABLE beta_feedback ADD COLUMN IF NOT EXISTS status VARCHAR(16) DEFAULT 'OPEN'",
            ):
                await conn.execute(text(stmt))
