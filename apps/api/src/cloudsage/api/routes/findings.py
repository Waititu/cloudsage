from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from cloudsage.db.session import get_db
from cloudsage.services.findings_service import FindingsService

router = APIRouter(prefix="/inventory/findings", tags=["Inventory Findings"])
Database = Annotated[Session, Depends(get_db)]


@router.post("/evaluate/{run_id}")
def evaluate_findings(run_id: str, session: Database):
    try:
        return FindingsService(session).evaluate(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("")
def list_findings(
    session: Database,
    account_id: str,
    status: Annotated[str | None, Query(pattern="^(open|accepted|dismissed|resolved)$")] = None,
    severity: Annotated[str | None, Query(pattern="^(low|medium|high|critical)$")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return FindingsService(session).list_findings(
        account_id,
        status=status,
        severity=severity,
        limit=limit,
        offset=offset,
    )


@router.get("/{finding_id}")
def get_finding(finding_id: str, session: Database):
    result = FindingsService(session).get_finding(finding_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    return result
