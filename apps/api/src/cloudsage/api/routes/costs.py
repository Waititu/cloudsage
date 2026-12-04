from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException

from cloudsage.api.dependencies import get_cost_service
from cloudsage.services.cost_service import CostService

router = APIRouter(prefix="/costs", tags=["Costs"])

CostServiceDependency = Annotated[
    CostService,
    Depends(get_cost_service),
]


@router.get("/summary")
def cost_summary(
    start_date: date,
    end_date: date,
    service: CostServiceDependency,
    granularity: Literal["DAILY", "MONTHLY"] = "MONTHLY",
):
    try:
        return service.get_summary(start_date, end_date, granularity)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/services")
def service_breakdown(
    start_date: date,
    end_date: date,
    service: CostServiceDependency,
):
    try:
        return service.get_services(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
