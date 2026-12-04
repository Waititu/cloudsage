from datetime import date
from decimal import Decimal

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from cloudsage.models.cost import DailyCost, ServiceCost


class AnalyticsRepository:
    """Database-side aggregations for persisted AWS cost records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def daily_totals(
        self,
        start_date: date,
        end_date: date,
    ) -> list[dict]:
        statement = (
            select(
                DailyCost.cost_date,
                DailyCost.currency,
                func.sum(DailyCost.amount).label("amount"),
                func.max(cast(DailyCost.estimated, Integer)).label("estimated"),
            )
            .where(
                DailyCost.cost_date >= start_date,
                DailyCost.cost_date < end_date,
            )
            .group_by(DailyCost.cost_date, DailyCost.currency)
            .order_by(DailyCost.cost_date, DailyCost.currency)
        )

        return [
            {
                "date": row.cost_date,
                "currency": row.currency,
                "amount": Decimal(row.amount),
                "estimated": bool(row.estimated),
            }
            for row in self.session.execute(statement)
        ]

    def daily_totals_before(
        self,
        end_date: date,
        limit: int,
    ) -> list[dict]:
        """Return the latest persisted daily observations before end_date."""
        if limit < 1:
            raise ValueError("limit must be at least 1")

        statement = (
            select(
                DailyCost.cost_date,
                DailyCost.currency,
                func.sum(DailyCost.amount).label("amount"),
                func.max(cast(DailyCost.estimated, Integer)).label("estimated"),
            )
            .where(DailyCost.cost_date < end_date)
            .group_by(DailyCost.cost_date, DailyCost.currency)
            .order_by(DailyCost.cost_date.desc(), DailyCost.currency)
            .limit(limit)
        )

        rows = list(self.session.execute(statement))
        rows.reverse()

        return [
            {
                "date": row.cost_date,
                "currency": row.currency,
                "amount": Decimal(row.amount),
                "estimated": bool(row.estimated),
            }
            for row in rows
        ]

    def service_totals(
        self,
        start_date: date,
        end_date: date,
    ) -> list[dict]:
        statement = (
            select(
                ServiceCost.service,
                ServiceCost.currency,
                func.sum(ServiceCost.amount).label("amount"),
            )
            .where(
                ServiceCost.cost_date >= start_date,
                ServiceCost.cost_date < end_date,
            )
            .group_by(ServiceCost.service, ServiceCost.currency)
            .order_by(ServiceCost.currency, func.sum(ServiceCost.amount).desc())
        )

        return [
            {
                "service": row.service,
                "currency": row.currency,
                "amount": Decimal(row.amount),
            }
            for row in self.session.execute(statement)
        ]

    def service_daily_totals(
        self,
        start_date: date,
        end_date: date,
    ) -> list[dict]:
        statement = (
            select(
                ServiceCost.cost_date,
                ServiceCost.service,
                ServiceCost.currency,
                func.sum(ServiceCost.amount).label("amount"),
            )
            .where(
                ServiceCost.cost_date >= start_date,
                ServiceCost.cost_date < end_date,
            )
            .group_by(
                ServiceCost.cost_date,
                ServiceCost.service,
                ServiceCost.currency,
            )
            .order_by(ServiceCost.cost_date, ServiceCost.service)
        )

        return [
            {
                "date": row.cost_date,
                "service": row.service,
                "currency": row.currency,
                "amount": Decimal(row.amount),
            }
            for row in self.session.execute(statement)
        ]
