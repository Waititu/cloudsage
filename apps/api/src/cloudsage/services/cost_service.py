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
            }
        )
        totals = defaultdict(Decimal)
        estimated = False

        for record in records:
            if granularity == "MONTHLY":
                period_start = record.cost_date.replace(day=1).isoformat()
                if record.cost_date.month == 12:
                    period_end = date(
                        record.cost_date.year + 1,
                        1,
                        1,
                    ).isoformat()
                else:
                    period_end = date(
                        record.cost_date.year,
                        record.cost_date.month + 1,
                        1,
                    ).isoformat()
            else:
                period_start = record.cost_date.isoformat()
                period_end = (record.cost_date + timedelta(days=1)).isoformat()

            key = (period_start, period_end, record.currency)
            periods[key]["amount"] += record.amount
            periods[key]["estimated"] = periods[key]["estimated"] or record.estimated

            totals[record.currency] += record.amount
            estimated = estimated or record.estimated

        totals_by_currency = {
            currency: format_amount(amount) for currency, amount in sorted(totals.items())
        }
        single_currency = len(totals) == 1

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "granularity": granularity,
            "total_amount": (next(iter(totals_by_currency.values())) if single_currency else None),
            "currency": next(iter(totals)) if single_currency else None,
            "totals_by_currency": totals_by_currency,
            "estimated": estimated,
            "periods": [
                {
                    "start": key[0],
                    "end": key[1],
                    "currency": key[2],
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

        for record in records:
            services[(record.service, record.currency)] += record.amount

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "services": [
                {
                    "service": service,
                    "amount": format_amount(amount),
                    "currency": currency,
                }
                for (service, currency), amount in sorted(
                    services.items(),
                    key=lambda item: (item[0][1], -item[1]),
                )
            ],
        }
