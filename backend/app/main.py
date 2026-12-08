import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import accounts, analytics, apexpilot, auth, config, market, orders, positions, trades, ws
from app.apexpilot.bot_runner import bot_runner
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, init_db
from app.engine.execution import execution_engine, get_or_create_sim_config
from app.market_data.manager import market_data_manager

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
    market_data_manager.register_tick_callback(execution_engine.on_market_tick)
    await market_data_manager.start()
    await bot_runner.start()
    yield
    await bot_runner.stop()
    await market_data_manager.stop()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Live Market Paper Trading & Simulation Platform (Strictly Simulated Execution)",
    lifespan=lifespan,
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
app.include_router(ws.router)


@app.get("/health")
async def root_health():
    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "market_data": market_data_manager.health(),
    }
