import os
import sys
import pytest

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_paper_trading.db"
os.environ["ENABLE_SIMULATED_FALLBACK"] = "true"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base, engine


@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()
    if os.path.exists("test_paper_trading.db"):
        os.remove("test_paper_trading.db")
