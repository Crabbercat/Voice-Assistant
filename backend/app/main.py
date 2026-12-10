import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.api.voice_routes import router as voice_router
from app.api.voice_response_routes import router as voice_response_router
from app.core.config import settings
from app.services.smart_voice_service import smart_voice_service
from app.api.smart_voice_routes import router as smart_voice_router
from app.services.voice_service import (
    VoiceServiceUnavailableError,
    voice_service,
)
from app.services.thingsboard_service import thingsboard_service

from app.api.fan_routes import router as fan_router

logger = logging.getLogger(__name__)


async def _publish_thingsboard_telemetry() -> None:
    while True:
        try:
            await asyncio.to_thread(
                thingsboard_service.publish_current_telemetry
            )
        except Exception:
            logger.exception("ThingsBoard telemetry publish failed")
        await asyncio.sleep(settings.THINGSBOARD_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Starting %s", settings.APP_NAME)
    thingsboard_task: asyncio.Task[None] | None = None
    if settings.THINGSBOARD_ENABLED:
        if settings.THINGSBOARD_DEVICE_TOKEN:
            thingsboard_task = asyncio.create_task(
                _publish_thingsboard_telemetry(),
                name="thingsboard-telemetry",
            )
        else:
            logger.error(
                "ThingsBoard integration is enabled but "
                "THINGSBOARD_DEVICE_TOKEN is empty"
            )

    if settings.SMART_VOICE_ENABLED:
        if settings.SMART_VOICE_AUTO_START:
            try:
                await asyncio.to_thread(
                    smart_voice_service.start
                )
            except Exception:
                logger.exception(
                    "Smart voice auto-start failed"
                )

    elif settings.VOICE_AUTO_START and settings.VOICE_ENABLED:
        try:
            await asyncio.to_thread(voice_service.start)
        except VoiceServiceUnavailableError:
            logger.exception("Voice listener auto-start failed")
    elif settings.VOICE_AUTO_START:
        logger.warning("VOICE_AUTO_START is true but VOICE_ENABLED is false")

    try:
        yield
    finally:
        if thingsboard_task is not None:
            thingsboard_task.cancel()
            try:
                await thingsboard_task
            except asyncio.CancelledError:
                pass

        try:
            await asyncio.to_thread(
                smart_voice_service.stop
            )
        except Exception:
            logger.exception(
                "Smart voice did not stop cleanly"
            )

        try:
            await asyncio.to_thread(voice_service.stop)
        except VoiceServiceUnavailableError:
            logger.exception("Voice listener did not stop cleanly")
        logger.info("Stopping %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered Vietnamese smart home",
    lifespan=lifespan,
)
app.include_router(fan_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {"message": "Welcome to VietHome AI", "version": settings.APP_VERSION}


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": settings.APP_NAME}


app.include_router(router)
app.include_router(voice_router)
app.include_router(voice_response_router)


app.include_router(smart_voice_router)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
VOICE_MONITOR_DIR = PROJECT_ROOT / "tools" / "voice-monitor"

if VOICE_MONITOR_DIR.is_dir():
    app.mount(
        "/voice-monitor",
        StaticFiles(
            directory=VOICE_MONITOR_DIR,
            html=True,
        ),
        name="voice-monitor",
    )
