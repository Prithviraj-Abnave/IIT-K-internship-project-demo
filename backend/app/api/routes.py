from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.ai_routes import router as ai_router
from app.api.auth_routes import router as auth_router
from app.api.collab_routes import router as collab_router
from app.api.doc_routes import router as doc_router
from app.api.editor_routes import router as editor_router
from app.api.merge_routes import router as merge_router
from app.core.config import settings
from app.db.session import get_db
from app.schemas.workspace import HealthResponse

router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify API and PostgreSQL readiness."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database health check failed. Verify PostgreSQL is running and DATABASE_URL is valid.",
        ) from exc

    return HealthResponse(
        status="ok",
        database="connected",
        environment=settings.app_env,
        demo_auth_enabled=settings.demo_auth_enabled,
    )


router.include_router(auth_router)
router.include_router(doc_router)
router.include_router(editor_router)
router.include_router(merge_router)
router.include_router(ai_router)
router.include_router(collab_router)
