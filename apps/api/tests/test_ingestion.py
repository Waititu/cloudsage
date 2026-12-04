from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.models import DailyCost, ServiceCost
from cloudsage.services.ingestion_service import IngestionService


class FakeCostExplorerClient:
    def get_cost_and_usage(
        self,
        start_date,
        end_date,
        granularity,
        group_by_service=False,
    ):
        assert granularity == "DAILY"
        assert group_by_service is True

        return {
            "ResultsByTime": [
                {
                    "TimePeriod": {
                        "Start": "2026-11-01",
                        "End": "2026-11-02",
                    },
                    "Total": {
                        "UnblendedCost": {
                            "Amount": "12.50",
                            "Unit": "USD",
                        }
                    },
                    "Groups": [
                        {
                            "Keys": ["Amazon EC2"],
                            "Metrics": {
                                "UnblendedCost": {
                                    "Amount": "10.00",
                                    "Unit": "USD",
                                }
                            },
                        },
                        {
                            "Keys": ["Amazon VPC"],
                            "Metrics": {
                                "UnblendedCost": {
                                    "Amount": "2.50",
                                    "Unit": "USD",
                                }
                            },
                        },
                    ],
                    "Estimated": False,
                }
            ]
        }


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def test_ingestion_persists_daily_and_service_costs():
    session = make_session()
    service = IngestionService(FakeCostExplorerClient(), session)

    result = service.ingest(
        date(2026, 11, 1),
        date(2026, 11, 2),
    )

    daily_records = session.scalars(select(DailyCost)).all()
    service_records = session.scalars(select(ServiceCost)).all()

    assert result["days_processed"] == 1
    assert result["service_records_processed"] == 2
    assert len(daily_records) == 1
    assert daily_records[0].amount == Decimal("12.50")
    assert len(service_records) == 2

    session.close()


def test_repeated_ingestion_does_not_duplicate_records():
    session = make_session()
    service = IngestionService(FakeCostExplorerClient(), session)

    start_date = date(2026, 11, 1)
    end_date = date(2026, 11, 2)

    service.ingest(start_date, end_date)
    service.ingest(start_date, end_date)

    daily_records = session.scalars(select(DailyCost)).all()
    service_records = session.scalars(select(ServiceCost)).all()

    assert len(daily_records) == 1
    assert len(service_records) == 2

    session.close()


def test_ingestion_rejects_invalid_date_range():
    session = make_session()
    service = IngestionService(FakeCostExplorerClient(), session)

    try:
        service.ingest(
            date(2026, 11, 2),
            date(2026, 11, 1),
        )
    except ValueError as exc:
        assert str(exc) == "start_date must be earlier than end_date"
    else:
        raise AssertionError("Expected invalid date range to be rejected")

    session.close()
