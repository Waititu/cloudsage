from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from cloudsage.aws.inventory import RESOURCE_TYPES
from cloudsage.db.session import get_db
from cloudsage.services.inventory_service import InventoryService

router = APIRouter(prefix="/inventory", tags=["Inventory"])
Database = Annotated[Session, Depends(get_db)]


@router.post("/sync")
def sync_inventory(
    session: Database,
    regions: Annotated[list[str] | None, Query()] = None,
    resource_types: Annotated[list[str] | None, Query()] = None,
):
    try:
        return InventoryService(session).sync(
            regions=regions,
            resource_types=resource_types,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/runs")
def list_runs(
    session: Database,
    account_id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    return InventoryService(session).list_runs(account_id, limit)


@router.get("/runs/{run_id}")
def get_run(run_id: str, session: Database):
    result = InventoryService(session).get_run(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Inventory run not found")
    return result


@router.get("/resources")
def list_resources(
    session: Database,
    account_id: str,
    region: str | None = None,
    resource_type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if resource_type and resource_type not in RESOURCE_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported resource type")

    return InventoryService(session).list_resources(
        account_id=account_id,
        region=region,
        resource_type=resource_type,
        limit=limit,
        offset=offset,
    )


@router.get("/resources/{resource_id}")
def get_resource(resource_id: str, session: Database):
    result = InventoryService(session).get_resource(resource_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    return result


@router.get("/summary")
def inventory_summary(account_id: str, session: Database):
    return InventoryService(session).get_summary(account_id)
