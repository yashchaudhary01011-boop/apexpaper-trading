# ApexPaper — Live Market Paper Trading & Simulation Platform (MVP)

ApexPaper is a full-stack, dark-mode **Live Market Paper Trading & Simulation Platform** that synchronizes with real-time cryptocurrency market data over WebSockets while simulating realistic order execution on the backend.

> **Disclaimer**: This is strictly a paper-trading simulator using virtual funds. It never executes real-money trades or connects to broker order execution.

---

## Architecture Overview

```
Market Providers (Binance WS/REST -> Coinbase WS/REST -> Offline Fallback)
        │
        ▼
MarketDataManager (Normalization, Stale-Feed Detection, Candle Aggregation, Reconnect)
        │
        ├──► Backend ExecutionEngine (Latency, Spread, Slippage, Fees, Partial Fills, SL/TP/Trailing)
        │           │
        │           ▼
        │    PostgreSQL / SQLite (Transactional Accounts, Orders, Fills, Positions, Trades)
        │
        └──► WebSocket Broadcaster (/ws/stream) ──► Next.js Trading Terminal & Charts
```

### Tech Stack
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, `lightweight-charts` (TradingView), `lucide-react`
- **Backend**: FastAPI, SQLAlchemy 2.0 (Async), Pydantic v2, PyJWT + bcrypt, WebSockets, `httpx`
- **Database**: SQLite (`aiosqlite`) by default for zero-config local launch; PostgreSQL (`asyncpg`) for production/Docker
- **Cache / PubSub**: Optional Redis (`REDIS_URL`) with in-memory fallback

---

## Core Features Implemented
- **Live Market Data**: Real-time WebSocket ticks, bid/ask, 24h change, multi-timeframe candlestick charts (`1m`, `5m`, `15m`, `1h`, `4h`, `1d`), stale-feed detection, and automatic provider failover.
- **Modular Provider Architecture** (`backend/app/market_data/`): `BaseMarketDataProvider` interface with `BinanceCryptoProvider`, `CoinbaseCryptoProvider`, `SimulatedFallbackProvider`, and extensible stubs for NSE/BSE/MCX (`IndianEquitiesProvider`) and FX (`ForexProvider`).
- **Realistic Server-Side Execution Engine** (`backend/app/engine/execution.py`):
  - Order types: `MARKET`, `LIMIT`, `STOP`, `STOP_LIMIT`
  - Buy/Long & Sell/Short with configurable leverage & margin checks
  - Attached & editable Stop-Loss, Take-Profit, and Trailing-Stop orders
  - Configurable execution latency, spread, slippage (base + size impact), maker/taker fees, and partial-fill simulation
  - Daily loss limit & maximum drawdown circuit breakers
- **Portfolio, Analytics & Journal**:
  - Multiple virtual trading accounts & one-click account reset
  - Win rate, Profit Factor, Expectancy, Average R-multiple, Max Drawdown, Equity Curve, and breakdowns by Symbol / Strategy / Side
  - Editable Trading Journal with strategy tags, execution ratings, and notes
- **Simulator Admin Settings**: Live configuration of fees, spread, slippage, latency, partial fills, and stale-feed thresholds.

---

## Quick Start (Local Development)

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
API docs will be available at `http://localhost:8000/docs`.

### 2. Frontend
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000` and click **"Quick Launch Demo Account ($100,000)"** or register your own account.

---

## Environment Variables

### Backend (`backend/.env`)
| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./paper_trading.db` | Async SQLAlchemy DB URL (`postgresql+asyncpg://...` for Postgres) |
| `REDIS_URL` | `""` | Optional Redis URL |
| `SECRET_KEY` | `dev-only-...` | JWT signing secret (change in production!) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | JWT token lifetime |
| `PRIMARY_CRYPTO_PROVIDER` | `binance` | Primary market data adapter |
| `MARKET_STALE_THRESHOLD_MS` | `15000` | Max tick age before feed is flagged stale |
| `ENABLE_SIMULATED_FALLBACK` | `true` | Offline fallback if external WS feeds are unreachable |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed frontend origins |

### Frontend (`frontend/.env.local`)
| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | FastAPI backend base URL |
| `NEXT_PUBLIC_WS_URL` | `ws://localhost:8000/ws/stream` | Backend WebSocket stream URL |

---

## Running Automated Tests
```bash
cd backend
.venv\Scripts\pytest.exe -v
```

---

## Docker / Production Deployment
```bash
docker compose up --build -d
```
This starts PostgreSQL, Redis, the FastAPI backend (`:8000`), and the Next.js frontend (`:3000`).
