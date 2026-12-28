from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    WebSocket,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database.dependencies import get_db
from services.index_data_service import IndexFeedConnectionManager


router = APIRouter(
    prefix="/api/upstox/index-data",
    tags=["Index Live Data"],
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DASHBOARD_FILE = (
    PROJECT_ROOT / "templates" / "index_dashboard.html"
)


@router.on_event("shutdown")
async def shutdown_index_feeds():
    await IndexFeedConnectionManager.shutdown()


@router.head("/dashboard/{upstox_user_id}", include_in_schema=False)
@router.get("/dashboard/{upstox_user_id}")
def index_dashboard(
    request: Request,
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    try:
        IndexFeedConnectionManager.dashboard_user(db, upstox_user_id, request)
    except ValueError:
        return Response("Please login first.", status_code=401, media_type="text/plain",
                        headers={"Cache-Control": "no-store"})
    if not DASHBOARD_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="Index dashboard HTML file not found.",
        )

    response = Response(status_code=204) if request.method == "HEAD" else FileResponse(
        path=str(DASHBOARD_FILE),
        media_type="text/html",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@router.websocket("/feed/{upstox_user_id}")
async def index_data_websocket(
    websocket: WebSocket,
    upstox_user_id: str,
    db: Session = Depends(get_db),
):
    await IndexFeedConnectionManager.stream_indices(
        websocket=websocket,
        upstox_user_id=upstox_user_id,
        db=db,
    )
