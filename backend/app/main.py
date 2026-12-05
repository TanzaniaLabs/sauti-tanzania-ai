"""Sauti Tanzania AI — FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import admin, asr, auth, avatar, conversation, dataset, interview, nia_nzuri, tiktok_live, training, ws
from app.core.cache import cache_manager
from app.core.config import get_settings
from app.core.database import init_db
from app.core.security import get_client_ip

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Conversational Voice AI Platform for Tanzanian Kiswahili",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        client_ip = get_client_ip(request)
        allowed = await cache_manager.check_rate_limit(
            client_ip, settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        )
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded. Please try again shortly."},
            )
    return await call_next(request)


@app.get("/health")
async def health():
    cache_status = await cache_manager.health()
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "cache": cache_status,
    }


app.include_router(auth.router)
app.include_router(asr.router)
app.include_router(dataset.router)
app.include_router(training.router)
app.include_router(conversation.router)
app.include_router(interview.router)
app.include_router(admin.router)
app.include_router(ws.router)
app.include_router(tiktok_live.router)
app.include_router(nia_nzuri.router)
app.include_router(avatar.router)

avatars_dir = Path(__file__).resolve().parents[2] / "frontend" / "public" / "avatars"
if avatars_dir.exists():
    app.mount("/static/avatars", StaticFiles(directory=str(avatars_dir)), name="static-avatars")
