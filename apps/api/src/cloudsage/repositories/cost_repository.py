from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudsage.models.cost import DailyCost, ServiceCost


class CostRepository:
    def __init__(self, session: Session):
        self.session = session

    def save_daily_cost(
        self,
        cost_date: date,
        amount: Decimal,
        currency: str,
        estimated: bool,
    ) -> None:
        record = self.session.get(DailyCost, (cost_date, currency))

        if record is None:
            record = DailyCost(
                cost_date=cost_date,
                amount=amount,
                currency=currency,
                estimated=estimated,
            )
            self.session.add(record)
        else:
            record.amount = amount
            record.estimated = estimated

    def save_service_cost(
        self,
        cost_date: date,
        service: str,
        amount: Decimal,
        currency: str,
    ) -> None:
        record = self.session.get(
            ServiceCost,
            (cost_date, currency, service),
        )

        if record is None:
            record = ServiceCost(
                cost_date=cost_date,
                service=service,
                amount=amount,
                currency=currency,
            )
            self.session.add(record)
        else:
            record.amount = amount

    def get_daily_costs(
        self,
        start_date: date,
        end_date: date,
    ) -> list[DailyCost]:
        statement = (
            select(DailyCost)
            .where(
                DailyCost.cost_date >= start_date,
                DailyCost.cost_date < end_date,
            )
            .order_by(DailyCost.cost_date, DailyCost.currency)
        )
        return list(self.session.scalars(statement))

    def get_service_costs(
        self,
        start_date: date,
        end_date: date,
    ) -> list[ServiceCost]:
        statement = (
            select(ServiceCost)
            .where(
                ServiceCost.cost_date >= start_date,
                ServiceCost.cost_date < end_date,
            )
            .order_by(
                ServiceCost.cost_date,
                ServiceCost.currency,
                ServiceCost.service,
            )
        )
        return list(self.session.scalars(statement))
