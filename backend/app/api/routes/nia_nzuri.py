"""REST endpoints for the integrated NIA NZURI Swahili S2S PyTorch model."""

from fastapi import APIRouter

from app.services.nia_nzuri.engine import nia_nzuri_engine

router = APIRouter(prefix="/api/nia-nzuri", tags=["NIA NZURI S2S Model"])


@router.get("/status")
async def get_nia_nzuri_status():
    return nia_nzuri_engine.status()


@router.post("/forward-test")
async def test_nia_nzuri_forward():
    return nia_nzuri_engine.run_s2s_forward_test(duration_sec=1.0)
