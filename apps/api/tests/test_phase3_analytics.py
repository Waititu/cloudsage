from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cloudsage.analytics.anomaly_detection import AnomalyDetector
from cloudsage.db.base import Base
from cloudsage.models import DailyCost, MonthlyBudget, ServiceCost
from cloudsage.services.analytics_service import AnalyticsService
from cloudsage.services.budget_service import BudgetService


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine, expire_on_commit=False) as db:
        yield db

    engine.dispose()


def add_day(
    session: Session,
    cost_date: date,
    total: str,
    services: dict[str, str],
) -> None:
    session.add(
        DailyCost(
            cost_date=cost_date,
            amount=Decimal(total),
            currency="USD",
            estimated=False,
        )
    )

    for service, amount in services.items():
        session.add(
            ServiceCost(
                cost_date=cost_date,
                service=service,
                amount=Decimal(amount),
                currency="USD",
            )
        )

    session.flush()


def test_daily_trends_preserve_amounts_and_estimated_flag(session):
    add_day(
        session,
        date(2026, 11, 1),
        "10.125",
        {"Amazon EC2": "10.125"},
    )

    result = AnalyticsService(session).get_trends(
        date(2026, 11, 1),
        date(2026, 11, 3),
    )

    assert result["granularity"] == "DAILY"
    assert result["totals"] == [{"currency": "USD", "amount": "10.125"}]
    assert result["periods"][0]["amount"] == "10.125"
    assert result["periods"][0]["estimated"] is False


def test_monthly_trends_group_daily_records(session):
    add_day(session, date(2026, 11, 1), "10", {"EC2": "10"})
    add_day(session, date(2026, 11, 2), "20", {"EC2": "20"})

    result = AnalyticsService(session).get_trends(
        date(2026, 11, 1),
        date(2026, 12, 1),
        "MONTHLY",
    )

    assert len(result["periods"]) == 1
    assert result["periods"][0]["amount"] == "30"


def test_comparison_uses_equal_length_previous_period(session):
    add_day(session, date(2026, 10, 30), "10", {"EC2": "10"})
    add_day(session, date(2026, 10, 31), "10", {"EC2": "10"})
    add_day(session, date(2026, 11, 1), "30", {"EC2": "30"})
    add_day(session, date(2026, 11, 2), "30", {"EC2": "30"})

    result = AnalyticsService(session).get_comparison(
        date(2026, 11, 1),
        date(2026, 11, 3),
    )

    comparison = result["comparisons"][0]

    assert comparison["current_amount"] == "60"
    assert comparison["previous_amount"] == "20"
    assert comparison["absolute_change"] == "40"
    assert comparison["percentage_change"] == "200.00"
    assert comparison["direction"] == "increase"


def test_service_contribution_and_concentration(session):
    add_day(
        session,
        date(2026, 11, 1),
        "100",
        {"EC2": "70", "S3": "20", "ECR": "10"},
    )

    result = AnalyticsService(session).get_services(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    assert result["services"][0]["service"] == "EC2"
    assert result["services"][0]["contribution_percent"] == "70.00"
    assert result["concentration"][0]["top_three_contribution_percent"] == "100.00"


def test_growth_includes_new_service(session):
    add_day(session, date(2026, 10, 31), "10", {"EC2": "10"})
    add_day(session, date(2026, 11, 1), "15", {"EC2": "10", "S3": "5"})

    result = AnalyticsService(session).get_growth(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    s3 = next(item for item in result["services"] if item["service"] == "S3")
    assert s3["current_amount"] == "5"
    assert s3["previous_amount"] == "0"
    assert s3["percentage_change"] is None


def test_anomaly_detector_finds_large_increase():
    records = [
        {
            "date": date(2026, 11, day),
            "currency": "USD",
            "amount": Decimal("1"),
            "estimated": False,
        }
        for day in range(1, 9)
    ]
    records[-1]["amount"] = Decimal("5")

    result = AnomalyDetector().detect(records)

    assert len(result["anomalies"]) == 1
    assert result["anomalies"][0]["observed_amount"] == "5"
    assert result["anomalies"][0]["baseline_amount"] == "1"


def test_anomaly_detector_reports_insufficient_history():
    records = [
        {
            "date": date(2026, 11, day),
            "currency": "USD",
            "amount": Decimal("1"),
            "estimated": False,
        }
        for day in range(1, 4)
    ]

    result = AnomalyDetector().detect(records)

    assert result["anomalies"] == []
    assert len(result["insufficient_history"]) == 3


def test_budget_create_update_and_utilization(session):
    add_day(
        session,
        date(2026, 11, 1),
        "75",
        {"EC2": "75"},
    )

    service = BudgetService(session)

    created = service.upsert(
        budget_month=date(2026, 11, 1),
        currency="USD",
        amount=Decimal("100"),
        warning_threshold=Decimal("0.80"),
        critical_threshold=Decimal("1.00"),
    )

    assert created["budget_amount"] == "100"

    updated = service.upsert(
        budget_month=date(2026, 11, 1),
        currency="USD",
        amount=Decimal("90"),
        warning_threshold=Decimal("0.80"),
        critical_threshold=Decimal("1.00"),
    )

    assert updated["budget_amount"] == "90"

    result = service.list_budgets(date(2026, 11, 1))
    budget = result["budgets"][0]

    assert budget["actual_amount"] == "75"
    assert budget["utilization_percent"] == "83.33"
    assert budget["status"] == "warning"


def test_budget_sums_all_daily_costs_for_currency(session):
    add_day(
        session,
        date(2026, 11, 1),
        "10",
        {"EC2": "10"},
    )
    add_day(
        session,
        date(2026, 11, 2),
        "20",
        {"EC2": "20"},
    )
    add_day(
        session,
        date(2026, 11, 3),
        "30",
        {"EC2": "30"},
    )

    service = BudgetService(session)
    service.upsert(
        budget_month=date(2026, 11, 1),
        currency="USD",
        amount=Decimal("100"),
        warning_threshold=Decimal("0.80"),
        critical_threshold=Decimal("1.00"),
    )

    result = service.list_budgets(date(2026, 11, 1))
    budget = result["budgets"][0]

    assert budget["actual_amount"] == "60"
    assert budget["remaining_amount"] == "40"
    assert budget["utilization_percent"] == "60.00"
    assert budget["status"] == "within_budget"


def test_budget_with_no_cost_data_is_not_zero(session):
    BudgetService(session).upsert(
        budget_month=date(2026, 12, 1),
        currency="USD",
        amount=Decimal("100"),
        warning_threshold=Decimal("0.80"),
        critical_threshold=Decimal("1.00"),
    )

    result = BudgetService(session).list_budgets(date(2026, 12, 1))

    assert result["budgets"][0]["actual_amount"] is None
    assert result["budgets"][0]["status"] == "no_data"


def test_invalid_date_range_is_rejected(session):
    with pytest.raises(ValueError):
        AnalyticsService(session).get_trends(
            date(2026, 11, 2),
            date(2026, 11, 1),
        )


def test_monthly_budget_model_is_registered():
    assert MonthlyBudget.__tablename__ == "monthly_budgets"


def test_comparison_reports_missing_previous_period(session):
    add_day(
        session,
        date(2026, 11, 1),
        "30",
        {"EC2": "30"},
    )
    add_day(
        session,
        date(2026, 11, 2),
        "30",
        {"EC2": "30"},
    )

    result = AnalyticsService(session).get_comparison(
        date(2026, 11, 1),
        date(2026, 11, 3),
    )

    comparison = result["comparisons"][0]
    assert comparison["current_amount"] == "60"
    assert comparison["previous_amount"] is None
    assert comparison["absolute_change"] is None
    assert comparison["percentage_change"] is None
    assert comparison["direction"] == "insufficient_data"
    assert comparison["previous_coverage"]["observed_days"] == 0
    assert comparison["previous_coverage"]["complete"] is False


def test_growth_reports_missing_previous_period(session):
    add_day(
        session,
        date(2026, 11, 1),
        "15",
        {"EC2": "10", "S3": "5"},
    )

    result = AnalyticsService(session).get_growth(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    s3 = next(item for item in result["services"] if item["service"] == "S3")
    assert s3["current_amount"] == "5"
    assert s3["previous_amount"] is None
    assert s3["absolute_change"] is None
    assert s3["percentage_change"] is None
    assert s3["direction"] == "insufficient_data"


def test_growth_treats_absent_service_as_zero_with_complete_coverage(session):
    add_day(
        session,
        date(2026, 10, 30),
        "10",
        {"EC2": "10"},
    )
    add_day(
        session,
        date(2026, 10, 31),
        "10",
        {"EC2": "10"},
    )
    add_day(
        session,
        date(2026, 11, 1),
        "15",
        {"EC2": "10", "S3": "5"},
    )
    add_day(
        session,
        date(2026, 11, 2),
        "15",
        {"EC2": "10", "S3": "5"},
    )

    result = AnalyticsService(session).get_growth(
        date(2026, 11, 1),
        date(2026, 11, 3),
    )

    s3 = next(item for item in result["services"] if item["service"] == "S3")
    assert s3["current_amount"] == "10"
    assert s3["previous_amount"] == "0"
    assert s3["absolute_change"] == "10"
    assert s3["direction"] == "increase"


def test_anomalies_use_previous_persisted_observations(session):
    for day in range(1, 8):
        add_day(
            session,
            date(2026, 10, day),
            "1",
            {"EC2": "1"},
        )

    add_day(
        session,
        date(2026, 11, 1),
        "5",
        {"EC2": "5"},
    )

    result = AnalyticsService(session).get_anomalies(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    assert len(result["anomalies"]) == 1
    assert result["anomalies"][0]["date"] == "2026-11-01"
    assert result["anomalies"][0]["baseline_amount"] == "1"
    assert result["insufficient_history"] == []


def test_anomaly_warmup_records_are_not_returned(session):
    for day in range(1, 8):
        add_day(
            session,
            date(2026, 10, day),
            "1",
            {"EC2": "1"},
        )

    add_day(
        session,
        date(2026, 11, 1),
        "1",
        {"EC2": "1"},
    )

    result = AnalyticsService(session).get_anomalies(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    assert result["anomalies"] == []
    assert result["insufficient_history"] == []
    assert result["start_date"] == "2026-11-01"
    assert result["end_date"] == "2026-11-02"
