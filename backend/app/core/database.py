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
connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}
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
            await conn.execute(text("PRAGMA journal_mode=WAL"))
            await conn.execute(text("PRAGMA synchronous=NORMAL"))
            await conn.execute(text("PRAGMA busy_timeout=5000"))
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
            st_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(apexpilot_strategies)"))).fetchall()}
            if st_cols:
                for col, ddl in (
                    ("dsl_version", "ALTER TABLE apexpilot_strategies ADD COLUMN dsl_version VARCHAR(16) DEFAULT '2.0'"),
                    ("author_mode", "ALTER TABLE apexpilot_strategies ADD COLUMN author_mode VARCHAR(24) DEFAULT 'AI_ARCHITECT'"),
                    ("approval_status", "ALTER TABLE apexpilot_strategies ADD COLUMN approval_status VARCHAR(24) DEFAULT 'DRAFT'"),
                    ("approved_version", "ALTER TABLE apexpilot_strategies ADD COLUMN approved_version INTEGER"),
                    ("dsl_json", "ALTER TABLE apexpilot_strategies ADD COLUMN dsl_json TEXT"),
                    ("visual_graph_json", "ALTER TABLE apexpilot_strategies ADD COLUMN visual_graph_json TEXT"),
                ):
                    if col not in st_cols:
                        await conn.execute(text(ddl))
            sv_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(apexpilot_strategy_versions)"))).fetchall()}
            if sv_cols:
                for col, ddl in (
                    ("approval_status", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN approval_status VARCHAR(24) DEFAULT 'DRAFT'"),
                    ("dsl_json", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN dsl_json TEXT"),
                    ("visual_graph_json", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN visual_graph_json TEXT"),
                ):
                    if col not in sv_cols:
                        await conn.execute(text(ddl))
            pos_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(positions)"))).fetchall()}
            if pos_cols:
                for col, ddl in (
                    ("tp_targets_json", "ALTER TABLE positions ADD COLUMN tp_targets_json TEXT"),
                    ("executed_tp_indices_json", "ALTER TABLE positions ADD COLUMN executed_tp_indices_json TEXT DEFAULT '[]'"),
                    ("initial_quantity", "ALTER TABLE positions ADD COLUMN initial_quantity FLOAT"),
                ):
                    if col not in pos_cols:
                        await conn.execute(text(ddl))
            bt_cols = {row[1] for row in (await conn.execute(text("PRAGMA table_info(apexpilot_backtests)"))).fetchall()}
            if bt_cols:
                for col, ddl in (
                    ("status", "ALTER TABLE apexpilot_backtests ADD COLUMN status VARCHAR(24) DEFAULT 'COMPLETED'"),
                    ("progress_pct", "ALTER TABLE apexpilot_backtests ADD COLUMN progress_pct INTEGER DEFAULT 100"),
                    ("error_message", "ALTER TABLE apexpilot_backtests ADD COLUMN error_message TEXT"),
                    ("data_coverage_json", "ALTER TABLE apexpilot_backtests ADD COLUMN data_coverage_json TEXT"),
                    ("analytics_json", "ALTER TABLE apexpilot_backtests ADD COLUMN analytics_json TEXT"),
                ):
                    if col not in bt_cols:
                        await conn.execute(text(ddl))
            u_res = await conn.execute(text("PRAGMA table_info(users)"))
            u_cols = {row[1] for row in u_res.fetchall()}
            if "token_version" not in u_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 1"))

            for idx_stmt in (
                "CREATE INDEX IF NOT EXISTS ix_orders_symbol_status ON orders (symbol, status)",
                "CREATE INDEX IF NOT EXISTS ix_orders_account_status_created ON orders (account_id, status, created_at)",
                "CREATE INDEX IF NOT EXISTS ix_orders_account_client_id ON orders (account_id, client_order_id)",
                "CREATE INDEX IF NOT EXISTS ix_positions_account_symbol ON positions (account_id, symbol)",
                "CREATE INDEX IF NOT EXISTS ix_trades_account_closed ON trades (account_id, closed_at)",
                "CREATE INDEX IF NOT EXISTS ix_trades_account_strat_closed ON trades (account_id, strategy_tag, closed_at)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_strategies_user_updated ON apexpilot_strategies (user_id, updated_at)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_strat_versions_strat_ver ON apexpilot_strategy_versions (strategy_id, version)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_backtests_user_created ON apexpilot_backtests (user_id, created_at)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_bots_user_account ON apexpilot_bots (user_id, account_id)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_bot_notifs_bot ON apexpilot_notifications (bot_id)",
                "CREATE INDEX IF NOT EXISTS ix_apexpilot_bot_notifs_user_dedup ON apexpilot_notifications (user_id, dedup_key)",
                "CREATE INDEX IF NOT EXISTS ix_beta_sessions_active_hb ON user_sessions (is_active, last_heartbeat_at)",
            ):
                await conn.execute(text(idx_stmt))

    if not settings.DATABASE_URL.startswith("sqlite"):
        # PostgreSQL: check information_schema / pg_indexes first so existing columns/indexes
        # never acquire AccessExclusiveLock during zero-downtime rolling deploys, and run
        # missing DDLs in AUTOCOMMIT to prevent multi-table lock-order deadlocks.
        async with engine.connect() as ac_conn:
            ac_conn = await ac_conn.execution_options(isolation_level="AUTOCOMMIT")
            col_rows = (
                await ac_conn.execute(
                    text("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public'")
                )
            ).fetchall()
            existing_cols = {(r[0], r[1]) for r in col_rows}

            pg_col_migrations = (
                ("orders", "is_triggered", "ALTER TABLE orders ADD COLUMN IF NOT EXISTS is_triggered BOOLEAN DEFAULT FALSE"),
                ("simulator_configs", "mcx_premium_pct", "ALTER TABLE simulator_configs ADD COLUMN IF NOT EXISTS mcx_premium_pct FLOAT DEFAULT 15.3"),
                ("users", "role", "ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(16) DEFAULT 'USER'"),
                ("users", "beta_status", "ALTER TABLE users ADD COLUMN IF NOT EXISTS beta_status VARCHAR(16) DEFAULT 'APPROVED'"),
                ("users", "token_version", "ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER DEFAULT 1"),
                ("beta_product_events", "object_id", "ALTER TABLE beta_product_events ADD COLUMN IF NOT EXISTS object_id VARCHAR(64)"),
                ("beta_feedback", "status", "ALTER TABLE beta_feedback ADD COLUMN IF NOT EXISTS status VARCHAR(16) DEFAULT 'OPEN'"),
                ("apexpilot_strategies", "dsl_version", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS dsl_version VARCHAR(16) DEFAULT '2.0'"),
                ("apexpilot_strategies", "author_mode", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS author_mode VARCHAR(24) DEFAULT 'AI_ARCHITECT'"),
                ("apexpilot_strategies", "approval_status", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS approval_status VARCHAR(24) DEFAULT 'DRAFT'"),
                ("apexpilot_strategies", "approved_version", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS approved_version INTEGER"),
                ("apexpilot_strategies", "dsl_json", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS dsl_json TEXT"),
                ("apexpilot_strategies", "visual_graph_json", "ALTER TABLE apexpilot_strategies ADD COLUMN IF NOT EXISTS visual_graph_json TEXT"),
                ("apexpilot_strategy_versions", "approval_status", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN IF NOT EXISTS approval_status VARCHAR(24) DEFAULT 'DRAFT'"),
                ("apexpilot_strategy_versions", "dsl_json", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN IF NOT EXISTS dsl_json TEXT"),
                ("apexpilot_strategy_versions", "visual_graph_json", "ALTER TABLE apexpilot_strategy_versions ADD COLUMN IF NOT EXISTS visual_graph_json TEXT"),
                ("positions", "tp_targets_json", "ALTER TABLE positions ADD COLUMN IF NOT EXISTS tp_targets_json TEXT"),
                ("positions", "executed_tp_indices_json", "ALTER TABLE positions ADD COLUMN IF NOT EXISTS executed_tp_indices_json TEXT DEFAULT '[]'"),
                ("positions", "initial_quantity", "ALTER TABLE positions ADD COLUMN IF NOT EXISTS initial_quantity FLOAT"),
                ("apexpilot_backtests", "status", "ALTER TABLE apexpilot_backtests ADD COLUMN IF NOT EXISTS status VARCHAR(24) DEFAULT 'COMPLETED'"),
                ("apexpilot_backtests", "progress_pct", "ALTER TABLE apexpilot_backtests ADD COLUMN IF NOT EXISTS progress_pct INTEGER DEFAULT 100"),
                ("apexpilot_backtests", "error_message", "ALTER TABLE apexpilot_backtests ADD COLUMN IF NOT EXISTS error_message TEXT"),
                ("apexpilot_backtests", "data_coverage_json", "ALTER TABLE apexpilot_backtests ADD COLUMN IF NOT EXISTS data_coverage_json TEXT"),
                ("apexpilot_backtests", "analytics_json", "ALTER TABLE apexpilot_backtests ADD COLUMN IF NOT EXISTS analytics_json TEXT"),
            )
            for tbl, col, ddl in pg_col_migrations:
                if (tbl, col) not in existing_cols:
                    await ac_conn.execute(text(ddl))

            await ac_conn.execute(
                text("UPDATE users SET role = 'ADMIN' WHERE is_admin = TRUE AND (role IS NULL OR role = 'USER')")
            )

            idx_rows = (
                await ac_conn.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"))
            ).fetchall()
            existing_indexes = {r[0] for r in idx_rows}

            pg_indexes = (
                ("ix_orders_symbol_status", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_orders_symbol_status ON orders (symbol, status)"),
                ("ix_orders_account_status_created", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_orders_account_status_created ON orders (account_id, status, created_at)"),
                ("ix_orders_account_client_id", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_orders_account_client_id ON orders (account_id, client_order_id)"),
                ("ix_positions_account_symbol", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_positions_account_symbol ON positions (account_id, symbol)"),
                ("ix_trades_account_closed", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_trades_account_closed ON trades (account_id, closed_at)"),
                ("ix_trades_account_strat_closed", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_trades_account_strat_closed ON trades (account_id, strategy_tag, closed_at)"),
                ("ix_apexpilot_strategies_user_updated", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_strategies_user_updated ON apexpilot_strategies (user_id, updated_at)"),
                ("ix_apexpilot_strat_versions_strat_ver", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_strat_versions_strat_ver ON apexpilot_strategy_versions (strategy_id, version)"),
                ("ix_apexpilot_backtests_user_created", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_backtests_user_created ON apexpilot_backtests (user_id, created_at)"),
                ("ix_apexpilot_bots_user_account", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_bots_user_account ON apexpilot_bots (user_id, account_id)"),
                ("ix_apexpilot_bot_notifs_bot", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_bot_notifs_bot ON apexpilot_notifications (bot_id)"),
                ("ix_apexpilot_bot_notifs_user_dedup", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_apexpilot_bot_notifs_user_dedup ON apexpilot_notifications (user_id, dedup_key)"),
                ("ix_beta_sessions_active_hb", "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_beta_sessions_active_hb ON user_sessions (is_active, last_heartbeat_at)"),
            )
            for idx_name, idx_ddl in pg_indexes:
                if idx_name not in existing_indexes:
                    await ac_conn.execute(text(idx_ddl))
