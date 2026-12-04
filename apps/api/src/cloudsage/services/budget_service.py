from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudsage.models.budget import MonthlyBudget
from cloudsage.repositories.analytics_repository import AnalyticsRepository
from cloudsage.services.analytics_service import money, percentage


class BudgetService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = AnalyticsRepository(session)

    def upsert(
        self,
        budget_month: date,
        currency: str,
        amount: Decimal,
        warning_threshold: Decimal,
        critical_threshold: Decimal,
    ) -> dict:
        if budget_month.day != 1:
            raise ValueError("budget_month must be the first day of a month")
        if amount <= 0:
            raise ValueError("budget amount must be positive")
        if not 0 < warning_threshold < critical_threshold <= 2:
            raise ValueError("invalid budget thresholds")

        statement = select(MonthlyBudget).where(
            MonthlyBudget.budget_month == budget_month,
            MonthlyBudget.currency == currency,
        )
        budget = self.session.scalar(statement)

        if budget is None:
            budget = MonthlyBudget(
                budget_month=budget_month,
                currency=currency,
                amount=amount,
                warning_threshold=warning_threshold,
                critical_threshold=critical_threshold,
            )
            self.session.add(budget)
        else:
            budget.amount = amount
            budget.warning_threshold = warning_threshold
            budget.critical_threshold = critical_threshold

        try:
            self.session.commit()
            self.session.refresh(budget)
        except Exception:
            self.session.rollback()
            raise

        return {
            "budget_month": budget.budget_month.isoformat(),
            "currency": budget.currency,
            "budget_amount": money(budget.amount),
            "warning_threshold": money(budget.warning_threshold),
            "critical_threshold": money(budget.critical_threshold),
        }

    def list_budgets(self, budget_month: date) -> dict:
        if budget_month.day != 1:
            raise ValueError("budget_month must be the first day of a month")

        budgets = list(
            self.session.scalars(
                select(MonthlyBudget)
                .where(MonthlyBudget.budget_month == budget_month)
                .order_by(MonthlyBudget.currency)
            )
        )

        if budget_month.month == 12:
            next_month = date(budget_month.year + 1, 1, 1)
        else:
            next_month = date(budget_month.year, budget_month.month + 1, 1)

        actuals = self.repository.daily_totals(budget_month, next_month)
        actual_by_currency: dict[str, Decimal] = {}

        for record in actuals:
            currency = record["currency"]
            actual_by_currency[currency] = (
                actual_by_currency.get(currency, Decimal("0")) + record["amount"]
            )

        results = []

        for budget in budgets:
            actual = actual_by_currency.get(budget.currency)
            utilization = actual / budget.amount if actual is not None else None

            if utilization is None:
                status = "no_data"
            elif utilization >= budget.critical_threshold:
                status = "critical"
            elif utilization >= budget.warning_threshold:
                status = "warning"
            else:
                status = "within_budget"

            results.append(
                {
                    "budget_month": budget.budget_month.isoformat(),
                    "currency": budget.currency,
                    "budget_amount": money(budget.amount),
                    "actual_amount": money(actual) if actual is not None else None,
                    "remaining_amount": (
                        money(budget.amount - actual) if actual is not None else None
                    ),
                    "utilization_percent": (
                        percentage(utilization * Decimal("100"))
                        if utilization is not None
                        else None
                    ),
                    "warning_threshold": money(budget.warning_threshold),
                    "critical_threshold": money(budget.critical_threshold),
                    "status": status,
                }
            )

        return {
            "budget_month": budget_month.isoformat(),
            "budgets": results,
        }
