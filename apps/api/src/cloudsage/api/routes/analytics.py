from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from cloudsage.db.session import get_db
from cloudsage.schemas.analytics import MonthlyBudgetInput
from cloudsage.services.analytics_service import AnalyticsService
from cloudsage.services.budget_service import BudgetService

router = APIRouter(prefix="/analytics", tags=["Analytics"])

Database = Annotated[Session, Depends(get_db)]


@router.get("/trends")
def trends(
    session: Database,
    start_date: date,
    end_date: date,
    granularity: Annotated[str, Query(pattern="^(DAILY|MONTHLY)$")] = "DAILY",
):
    try:
        return AnalyticsService(session).get_trends(
            start_date,
            end_date,
            granularity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/comparison")
def comparison(
    session: Database,
    start_date: date,
    end_date: date,
):
    try:
        return AnalyticsService(session).get_comparison(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/services")
def services(
    session: Database,
    start_date: date,
    end_date: date,
):
    try:
        return AnalyticsService(session).get_services(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/growth")
def growth(
    session: Database,
    start_date: date,
    end_date: date,
):
    try:
        return AnalyticsService(session).get_growth(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/anomalies")
def anomalies(
    session: Database,
    start_date: date,
    end_date: date,
):
    try:
        return AnalyticsService(session).get_anomalies(
            start_date,
            end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/budgets")
def budgets(
    session: Database,
    budget_month: date,
):
    try:
        return BudgetService(session).list_budgets(budget_month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/budgets")
def upsert_budget(
    payload: MonthlyBudgetInput,
    session: Database,
):
    try:
        return BudgetService(session).upsert(
            budget_month=payload.budget_month,
            currency=payload.currency,
            amount=payload.amount,
            warning_threshold=payload.warning_threshold,
            critical_threshold=payload.critical_threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
