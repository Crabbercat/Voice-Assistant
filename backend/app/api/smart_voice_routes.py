import asyncio

from fastapi import APIRouter, HTTPException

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
