from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from cloudsage.repositories.analytics_repository import AnalyticsRepository

ZERO = Decimal("0")
HUNDRED = Decimal("100")
TWO_PLACES = Decimal("0.01")


def money(value: Decimal) -> str:
    """Serialize monetary values without insignificant trailing zeros."""
    return format(value.normalize(), "f")


def percentage(value: Decimal) -> str:
    return format(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP), "f")


def month_start(value: date) -> date:
    return value.replace(day=1)


class AnalyticsService:
    def __init__(self, session: Session) -> None:
        self.repository = AnalyticsRepository(session)

    @staticmethod
    def validate_dates(start_date: date, end_date: date) -> None:
        if start_date >= end_date:
            raise ValueError("start_date must be earlier than end_date")

    @staticmethod
    def _group_by_currency(records: list[dict]) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = defaultdict(lambda: ZERO)

        for record in records:
            totals[record["currency"]] += record["amount"]

        return dict(totals)

    @staticmethod
    def _coverage_by_currency(
        records: list[dict],
        start_date: date,
        end_date: date,
    ) -> dict[str, dict]:
        """Measure persisted daily coverage for each currency."""
        dates_by_currency: dict[str, set[date]] = defaultdict(set)

        for record in records:
            dates_by_currency[record["currency"]].add(record["date"])

        expected_days = (end_date - start_date).days

        return {
            currency: {
                "observed_days": len(observed_dates),
                "expected_days": expected_days,
                "complete": len(observed_dates) == expected_days,
            }
            for currency, observed_dates in dates_by_currency.items()
        }

    def get_trends(
        self,
        start_date: date,
        end_date: date,
        granularity: str = "DAILY",
    ) -> dict:
        self.validate_dates(start_date, end_date)

        if granularity not in {"DAILY", "MONTHLY"}:
            raise ValueError("granularity must be DAILY or MONTHLY")

        records = self.repository.daily_totals(start_date, end_date)
        periods: dict[tuple[str, str], dict] = {}

        for record in records:
            cost_date = record["date"]

            if granularity == "MONTHLY":
                period_start = month_start(cost_date)
                if period_start.month == 12:
                    period_end = date(period_start.year + 1, 1, 1)
                else:
                    period_end = date(
                        period_start.year,
                        period_start.month + 1,
                        1,
                    )
            else:
                period_start = cost_date
                period_end = cost_date + timedelta(days=1)

            key = (period_start.isoformat(), record["currency"])

            if key not in periods:
                periods[key] = {
                    "start": period_start.isoformat(),
                    "end": period_end.isoformat(),
                    "currency": record["currency"],
                    "amount": ZERO,
                    "estimated": False,
                }

            periods[key]["amount"] += record["amount"]
            periods[key]["estimated"] |= record["estimated"]

        totals = self._group_by_currency(records)

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "granularity": granularity,
            "totals": [
                {"currency": currency, "amount": money(amount)}
                for currency, amount in sorted(totals.items())
            ],
            "periods": [
                {
                    **{key: value for key, value in period.items() if key != "amount"},
                    "amount": money(period["amount"]),
                }
                for _, period in sorted(periods.items())
            ],
        }

    def get_comparison(
        self,
        start_date: date,
        end_date: date,
    ) -> dict:
        self.validate_dates(start_date, end_date)
        duration = end_date - start_date
        previous_start = start_date - duration

        current = self.repository.daily_totals(start_date, end_date)
        previous = self.repository.daily_totals(previous_start, start_date)

        current_totals = self._group_by_currency(current)
        previous_totals = self._group_by_currency(previous)

        current_coverage = self._coverage_by_currency(current, start_date, end_date)
        previous_coverage = self._coverage_by_currency(previous, previous_start, start_date)

        currencies = sorted(
            set(current_totals)
            | set(previous_totals)
            | set(current_coverage)
            | set(previous_coverage)
        )

        comparisons = []

        for currency in currencies:
            current_status = current_coverage.get(
                currency,
                {
                    "observed_days": 0,
                    "expected_days": duration.days,
                    "complete": False,
                },
            )
            previous_status = previous_coverage.get(
                currency,
                {
                    "observed_days": 0,
                    "expected_days": duration.days,
                    "complete": False,
                },
            )

            comparable = current_status["complete"] and previous_status["complete"]

            current_amount = current_totals[currency] if current_status["complete"] else None
            previous_amount = previous_totals[currency] if previous_status["complete"] else None

            if comparable:
                change = current_amount - previous_amount
                change_percent = (
                    None
                    if previous_amount == ZERO
                    else percentage(change / previous_amount * HUNDRED)
                )
                direction = (
                    "increase" if change > ZERO else "decrease" if change < ZERO else "unchanged"
                )
                absolute_change = money(change)
            else:
                change_percent = None
                direction = "insufficient_data"
                absolute_change = None

            comparisons.append(
                {
                    "currency": currency,
                    "current_amount": (
                        money(current_amount) if current_amount is not None else None
                    ),
                    "previous_amount": (
                        money(previous_amount) if previous_amount is not None else None
                    ),
                    "absolute_change": absolute_change,
                    "percentage_change": change_percent,
                    "direction": direction,
                    "current_coverage": current_status,
                    "previous_coverage": previous_status,
                }
            )

        return {
            "current_period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "previous_period": {
                "start_date": previous_start.isoformat(),
                "end_date": start_date.isoformat(),
            },
            "comparisons": comparisons,
        }

    def get_services(
        self,
        start_date: date,
        end_date: date,
    ) -> dict:
        self.validate_dates(start_date, end_date)

        records = self.repository.service_totals(start_date, end_date)
        totals = self._group_by_currency(records)
        services = []

        for currency, total in totals.items():
            currency_records = [record for record in records if record["currency"] == currency]

            for record in currency_records:
                contribution = record["amount"] / total * HUNDRED if total != ZERO else ZERO

                services.append(
                    {
                        "service": record["service"],
                        "currency": currency,
                        "amount": money(record["amount"]),
                        "contribution_percent": percentage(contribution),
                    }
                )

        services.sort(
            key=lambda item: (
                item["currency"],
                -Decimal(item["amount"]),
                item["service"],
            )
        )

        concentration = []

        for currency, total in sorted(totals.items()):
            currency_services = [item for item in services if item["currency"] == currency]
            top_three = sum(
                (Decimal(item["amount"]) for item in currency_services[:3]),
                ZERO,
            )

            concentration.append(
                {
                    "currency": currency,
                    "total_amount": money(total),
                    "top_three_amount": money(top_three),
                    "top_three_contribution_percent": percentage(top_three / total * HUNDRED)
                    if total
                    else "0.00",
                }
            )

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "services": services,
            "concentration": concentration,
        }

    def get_growth(
        self,
        start_date: date,
        end_date: date,
    ) -> dict:
        self.validate_dates(start_date, end_date)
        duration = end_date - start_date
        previous_start = start_date - duration

        current_daily = self.repository.daily_totals(start_date, end_date)
        previous_daily = self.repository.daily_totals(previous_start, start_date)

        current_coverage = self._coverage_by_currency(current_daily, start_date, end_date)
        previous_coverage = self._coverage_by_currency(previous_daily, previous_start, start_date)

        current = self.repository.service_totals(start_date, end_date)
        previous = self.repository.service_totals(previous_start, start_date)

        def keyed(records: list[dict]) -> dict[tuple[str, str], Decimal]:
            return {(record["service"], record["currency"]): record["amount"] for record in records}

        current_map = keyed(current)
        previous_map = keyed(previous)

        results = []

        for service, currency in sorted(set(current_map) | set(previous_map)):
            current_status = current_coverage.get(
                currency,
                {
                    "observed_days": 0,
                    "expected_days": duration.days,
                    "complete": False,
                },
            )
            previous_status = previous_coverage.get(
                currency,
                {
                    "observed_days": 0,
                    "expected_days": duration.days,
                    "complete": False,
                },
            )

            comparable = current_status["complete"] and previous_status["complete"]

            current_amount = (
                current_map.get((service, currency), ZERO) if current_status["complete"] else None
            )
            previous_amount = (
                previous_map.get((service, currency), ZERO) if previous_status["complete"] else None
            )

            if comparable:
                change = current_amount - previous_amount
                change_percent = (
                    percentage(change / previous_amount * HUNDRED)
                    if previous_amount != ZERO
                    else None
                )
                direction = (
                    "increase" if change > ZERO else "decrease" if change < ZERO else "unchanged"
                )
                absolute_change = money(change)
            else:
                change_percent = None
                direction = "insufficient_data"
                absolute_change = None

            results.append(
                {
                    "service": service,
                    "currency": currency,
                    "current_amount": (
                        money(current_amount) if current_amount is not None else None
                    ),
                    "previous_amount": (
                        money(previous_amount) if previous_amount is not None else None
                    ),
                    "absolute_change": absolute_change,
                    "percentage_change": change_percent,
                    "direction": direction,
                    "current_coverage": current_status,
                    "previous_coverage": previous_status,
                }
            )

        results.sort(
            key=lambda item: (
                item["currency"],
                -Decimal(item["absolute_change"]) if item["absolute_change"] is not None else ZERO,
                item["service"],
            )
        )

        return {
            "current_period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "previous_period": {
                "start_date": previous_start.isoformat(),
                "end_date": start_date.isoformat(),
            },
            "services": results,
        }

    def get_anomalies(
        self,
        start_date: date,
        end_date: date,
        minimum_observations: int = 7,
    ) -> dict:
        self.validate_dates(start_date, end_date)

        history = self.repository.daily_totals_before(
            start_date,
            minimum_observations,
        )
        requested = self.repository.daily_totals(start_date, end_date)

        from cloudsage.analytics.anomaly_detection import AnomalyDetector

        detected = AnomalyDetector(minimum_observations=minimum_observations).detect(
            history + requested
        )

        # Warm-up observations establish the baseline but are not report results.
        detected["anomalies"] = [
            item
            for item in detected["anomalies"]
            if start_date.isoformat() <= item["date"] < end_date.isoformat()
        ]
        detected["insufficient_history"] = [
            item
            for item in detected["insufficient_history"]
            if start_date.isoformat() <= item["date"] < end_date.isoformat()
        ]

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            **detected,
        }
