from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import desc, select

from app.api.deps import CurrentUser
from app.database.base import SessionLocal
from app.database.models import Campaign
from app.schemas.common import CampaignOut
from app.services.workflows import campaigns

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("", response_model=list[CampaignOut])
async def get_campaigns(user: CurrentUser) -> list[CampaignOut]:
    return await campaigns(user.id)


@router.get("/{campaign_id}")
async def get_campaign(campaign_id: str, user: CurrentUser) -> dict[str, Any]:
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None:
            from app.core.errors import NotFoundError

            raise NotFoundError(f"Campaign '{campaign_id}' not found")
        return {
            "id": campaign.id,
            "workflow_id": campaign.workflow_id,
            "name": campaign.name,
            "objective": campaign.objective,
            "strategy": campaign.strategy or {},
            "platforms": campaign.platforms or [],
            "status": campaign.status,
            "created_at": campaign.created_at,
            "updated_at": campaign.updated_at,
        }
