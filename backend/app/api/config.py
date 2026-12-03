from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.core.database import get_db
from app.engine.execution import get_or_create_sim_config
from app.market_data.manager import market_data_manager
from app.models.user import User
from app.schemas.config import SimulatorConfigResponse, SimulatorConfigUpdate

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("", response_model=SimulatorConfigResponse)
async def get_config(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await get_or_create_sim_config(db)


@router.patch("", response_model=SimulatorConfigResponse)
async def update_config(
    payload: SimulatorConfigUpdate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    cfg = await get_or_create_sim_config(db)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(cfg, field, val)
    await db.commit()
    await db.refresh(cfg)
    market_data_manager.set_mcx_premium_pct(cfg.mcx_premium_pct)
    return cfg
