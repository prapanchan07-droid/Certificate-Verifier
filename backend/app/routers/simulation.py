from fastapi import APIRouter, File, UploadFile
from fastapi.responses import StreamingResponse

from app.services.simulation_service import VirtualScannerSimulationService


router = APIRouter(prefix="/api/simulation/scanner", tags=["Simulated Operations"])
simulation_service = VirtualScannerSimulationService()


@router.post("/sessions")
async def create_virtual_scanner_session(payload: dict):
    """Create an in-memory virtual scanner session (no physical scanner used)."""
    return simulation_service.create_session(payload.get("doc_type", ""))


@router.post("/sessions/{session_id}/imaging/step-1")
async def simulated_imaging_step_1(session_id: str):
    return await simulation_service.run_step(session_id, 1)


@router.post("/sessions/{session_id}/imaging/step-2")
async def simulated_imaging_step_2(
    session_id: str,
    file: UploadFile = File(...),
):
    return await simulation_service.run_step(session_id, 2, file)


@router.post("/sessions/{session_id}/imaging/step-3")
async def simulated_imaging_step_3(session_id: str):
    return await simulation_service.run_step(session_id, 3)


@router.get("/sessions/{session_id}/report")
async def simulated_session_report(session_id: str):
    pdf = simulation_service.get_report(session_id)
    return StreamingResponse(
        iter([pdf]),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=simulated_verification_report.pdf"},
    )
