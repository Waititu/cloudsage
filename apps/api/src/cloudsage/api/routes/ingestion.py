from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from cloudsage.api.dependencies import get_ingestion_service
from cloudsage.services.ingestion_service import IngestionService

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])

IngestionDependency = Annotated[
    IngestionService,
    Depends(get_ingestion_service),
]


@router.post("/costs")
def ingest_costs(
    start_date: date,
    end_date: date,
    service: IngestionDependency,
):
    try:
        return service.ingest(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
