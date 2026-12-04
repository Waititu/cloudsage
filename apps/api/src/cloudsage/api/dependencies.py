from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from cloudsage.aws.cost_explorer import get_cost_explorer_client
from cloudsage.db.session import get_db
from cloudsage.services.cost_service import CostService
from cloudsage.services.ingestion_service import IngestionService

DatabaseSession = Annotated[Session, Depends(get_db)]


def get_cost_service(
    session: DatabaseSession,
) -> CostService:
    return CostService(session)


def get_ingestion_service(
    session: DatabaseSession,
) -> IngestionService:
    return IngestionService(get_cost_explorer_client(), session)
