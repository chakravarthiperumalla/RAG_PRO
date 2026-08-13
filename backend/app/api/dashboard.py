"""Dashboard route."""
from fastapi import APIRouter

from app.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
async def get_dashboard(current_user: CurrentUser, db: DbSession) -> DashboardResponse:
    """Return counts and recent activity for the signed-in user."""
    return DashboardService(db).build(current_user.id)
