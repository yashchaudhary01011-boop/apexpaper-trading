import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import select, update
from app.api import accounts, analytics, apexpilot, auth, beta, config, founder, market, orders, positions, trades, ws
from app.apexpilot.bot_runner import bot_runner
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.monitoring import get_or_create_beta_access, record_reliability_event
from app.core.security import hash_password
from app.engine.execution import execution_engine, get_or_create_sim_config
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import BacktestRun
from app.models.user import User

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as db:
        cfg = await get_or_create_sim_config(db)
        market_data_manager.set_mcx_premium_pct(cfg.mcx_premium_pct)
        await get_or_create_beta_access(db)
        # Ensure shared demo_trader never retains ADMIN privileges
        demo_u = (await db.execute(select(User).where(User.username == "demo_trader"))).scalar_one_or_none()
        if demo_u and (demo_u.is_admin or demo_u.role == "ADMIN"):
            demo_u.is_admin = False
            demo_u.role = "USER"
        # Seed or promote configured Founder ADMIN account if FOUNDER_EMAIL is set
        if settings.FOUNDER_EMAIL:
            f_user = (await db.execute(select(User).where(User.email == settings.FOUNDER_EMAIL))).scalar_one_or_none()
            if f_user:
                f_user.is_admin = True
                f_user.role = "ADMIN"
                f_user.beta_status = "APPROVED"
            elif settings.FOUNDER_PASSWORD:
                f_user = User(
                    email=settings.FOUNDER_EMAIL,
                    username=settings.FOUNDER_USERNAME or "founder",
                    hashed_password=hash_password(settings.FOUNDER_PASSWORD),
                    is_admin=True,
                    role="ADMIN",
                    beta_status="APPROVED",
                )
                db.add(f_user)
                await db.flush()
                db.add(
                    TradingAccount(
                        user_id=f_user.id,
                        name="Founder Paper Account",
                        initial_balance=100000.0,
                        balance=100000.0,
                        peak_equity=100000.0,
                        daily_start_equity=100000.0,
                    )
                )
        await db.execute(
            update(BacktestRun)
            .where(BacktestRun.status.in_(["QUEUED", "RUNNING"]))
            .values(
                status="FAILED",
                error_message="Interrupted by server restart; please re-run.",
            )
        )
        await db.commit()
    market_data_manager.register_tick_callback(execution_engine.on_market_tick)
    await market_data_manager.start()
    await bot_runner.start()
    yield
    await bot_runner.stop()
    await market_data_manager.stop()


is_prod = settings.ENVIRONMENT.lower() == "production"
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Live Market Paper Trading & Simulation Platform (Strictly Simulated Execution)",
    lifespan=lifespan,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(orders.router)
app.include_router(positions.router)
app.include_router(trades.router)
app.include_router(analytics.router)
app.include_router(market.router)
app.include_router(config.router)
app.include_router(apexpilot.router)
app.include_router(beta.router)
app.include_router(founder.router)
app.include_router(ws.router)


@app.middleware("http")
async def reliability_monitoring_middleware(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        await record_reliability_event(
            "api_failure", "critical", str(request.url.path), str(exc), latency_ms=elapsed_ms
        )
        raise
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    if response.status_code >= 500:
        await record_reliability_event(
            "api_failure",
            "critical",
            str(request.url.path),
            f"HTTP {response.status_code}",
            latency_ms=elapsed_ms,
        )
    elif elapsed_ms > 3000.0 and not str(request.url.path).startswith("/api/apexpilot/backtest"):
        await record_reliability_event(
            "slow_response",
            "warning",
            str(request.url.path),
            f"Slow response {elapsed_ms}ms",
            latency_ms=elapsed_ms,
        )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.get("/health")
async def root_health():
    from app.services.ws_broadcaster import ws_broadcaster

    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "execution_mode": "PAPER_TRADING_ONLY",
        "bot_runner_running": bot_runner._running,
        "ws_connections": ws_broadcaster.stats(),
        "market_data": market_data_manager.health(),
    }
