from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel
from app.db.session import get_db
from app.db.models import Restaurant, CostRecord, Plan

router = APIRouter()


class RestaurantCreate(BaseModel):
    name: str
    whatsapp_number: str
    plan: Plan = Plan.free
    system_prompt: str = ""
    enabled_tools: list[str] = []


@router.post("/restaurants", status_code=201)
async def create_restaurant(payload: RestaurantCreate, db: AsyncSession = Depends(get_db)):
    restaurant = Restaurant(
        name=payload.name,
        whatsapp_number=payload.whatsapp_number,
        plan=payload.plan,
        system_prompt=payload.system_prompt or None,
        tool_config={"enabled_tools": payload.enabled_tools},
    )
    db.add(restaurant)
    await db.commit()
    await db.refresh(restaurant)
    return {"id": restaurant.id, "name": restaurant.name}


@router.get("/restaurants/{restaurant_id}/costs")
async def get_costs(restaurant_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(
            func.sum(CostRecord.input_tokens).label("total_input"),
            func.sum(CostRecord.output_tokens).label("total_output"),
            func.sum(CostRecord.cache_read_tokens).label("total_cache_read"),
        ).where(CostRecord.restaurant_id == restaurant_id)
    )
    row = result.one()
    return {
        "restaurant_id": restaurant_id,
        "total_input_tokens": row.total_input or 0,
        "total_output_tokens": row.total_output or 0,
        "total_cache_read_tokens": row.total_cache_read or 0,
    }
