from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from cloudsage.repositories.cost_repository import CostRepository


def format_amount(amount: Decimal) -> str:
    """Serialize monetary amounts without insignificant trailing zeros."""
    return format(amount.normalize(), "f")


class CostService:
    def __init__(self, session: Session):
        self.repository = CostRepository(session)

    @staticmethod
    def validate_dates(start_date: date, end_date: date) -> None:
        if start_date >= end_date:
            raise ValueError("start_date must be earlier than end_date")

    def get_summary(
        self,
        start_date: date,
        end_date: date,
        granularity: str,
    ) -> dict:
        self.validate_dates(start_date, end_date)

        if granularity not in {"DAILY", "MONTHLY"}:
            raise ValueError("granularity must be DAILY or MONTHLY")

        records = self.repository.get_daily_costs(start_date, end_date)

        periods = defaultdict(
            lambda: {
                "amount": Decimal("0"),
                "estimated": False,
                "currency": "USD",
            }
        )

        total = Decimal("0")
        estimated = False

        for record in records:
            if granularity == "MONTHLY":
                period_start = record.cost_date.replace(day=1).isoformat()
                if record.cost_date.month == 12:
                    period_end = date(record.cost_date.year + 1, 1, 1).isoformat()
                else:
                    period_end = date(
                        record.cost_date.year,
                        record.cost_date.month + 1,
                        1,
                    ).isoformat()
                key = (period_start, period_end)
            else:
                key = (
                    record.cost_date.isoformat(),
                    (record.cost_date + timedelta(days=1)).isoformat(),
                )

            periods[key]["amount"] += record.amount
            periods[key]["estimated"] = periods[key]["estimated"] or record.estimated
            periods[key]["currency"] = record.currency

            total += record.amount
            estimated = estimated or record.estimated

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "granularity": granularity,
            "total_amount": format_amount(total),
            "currency": records[0].currency if records else "USD",
            "estimated": estimated,
            "periods": [
                {
                    "start": key[0],
                    "end": key[1],
                    "amount": format_amount(value["amount"]),
                    "estimated": value["estimated"],
                }
                for key, value in sorted(periods.items())
            ],
        }

    def get_services(
        self,
        start_date: date,
        end_date: date,
    ) -> dict:
        self.validate_dates(start_date, end_date)

        records = self.repository.get_service_costs(start_date, end_date)
        services = defaultdict(Decimal)
        currencies = {}

        for record in records:
            services[record.service] += record.amount
            currencies[record.service] = record.currency

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "services": [
                {
                    "service": service,
                    "amount": format_amount(amount),
                    "currency": currencies[service],
                }
                for service, amount in sorted(
                    services.items(),
                    key=lambda item: item[1],
                    reverse=True,
                )
            ],
        }
