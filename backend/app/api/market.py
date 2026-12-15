from dataclasses import asdict
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from app.market_data.manager import market_data_manager
from app.market_data.order_flow import order_flow_service

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/instruments")
async def list_instruments():
    instruments = market_data_manager.get_instruments()
    result = []
    for inst in instruments:
        tick = market_data_manager.get_latest_tick(inst.symbol)
        result.append(
            {
                **asdict(inst),
                "tick": asdict(tick) if tick else None,
            }
        )
    return result


@router.get("/candles/{symbol}")
async def get_candles(
    symbol: str,
    timeframe: str = Query(default="1m", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    limit: int = Query(default=200, ge=10, le=500),
):
    inst = market_data_manager.get_instrument(symbol)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instrument {symbol} not found")
    candles = await market_data_manager.get_candles(symbol.upper(), timeframe, limit)
    return [asdict(c) for c in candles]


@router.get("/orderflow/{symbol}")
async def get_order_flow(
    symbol: str,
    timeframe: str = Query(default="1m", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    step: Optional[float] = Query(default=None, gt=0),
    limit: int = Query(default=12, ge=3, le=30),
):
    inst = market_data_manager.get_instrument(symbol)
    if not inst:
        raise HTTPException(status_code=404, detail=f"Instrument {symbol} not found")
    return await order_flow_service.get_footprint_and_liquidity(
        symbol=symbol.upper(),
        timeframe=timeframe,
        step=step,
        candle_limit=limit,
    )


@router.get("/health")
async def market_health():
    return asdict(market_data_manager.health())
