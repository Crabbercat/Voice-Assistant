import asyncio

from fastapi import APIRouter, HTTPException, Query

from app.services.smart_voice_history import (
    get_history,
    get_statistics
)

from app.core.config import settings
from app.services.smart_voice_service import smart_voice_service

router = APIRouter(
    prefix="/api/smart-voice",
    tags=["Smart Voice Assistant"]
)


@router.get("/status")
async def get_status():
    return await asyncio.to_thread(
        smart_voice_service.get_status
    )


@router.post("/start")
async def start_assistant():
    if not settings.SMART_VOICE_ENABLED:
        raise HTTPException(
            status_code=409,
            detail="Smart voice is disabled"
        )

    try:
        return await asyncio.to_thread(
            smart_voice_service.start
        )

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error


@router.post("/stop")
async def stop_assistant():
    try:
        return await asyncio.to_thread(
            smart_voice_service.stop
        )

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error


@router.get("/history")
async def history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0)
):
    return await asyncio.to_thread(
        get_history,
        limit,
        offset
    )


@router.get("/statistics")
async def statistics(
    days: int = Query(default=7, ge=1, le=365)
):
    return await asyncio.to_thread(
        get_statistics,
        days
    )
