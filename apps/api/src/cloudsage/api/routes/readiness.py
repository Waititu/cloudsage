from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from cloudsage.db.session import get_db

router = APIRouter(tags=["Health"])

DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/ready")
def readiness(session: DatabaseSession):
    session.execute(text("SELECT 1"))
    return {
        "status": "ready",
        "database": "connected",
    }
