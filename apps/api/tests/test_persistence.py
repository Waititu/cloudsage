from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.models import DailyCost, ServiceCost
from cloudsage.repositories.cost_repository import CostRepository
from cloudsage.services.cost_service import CostService


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def test_save_and_read_daily_cost():
    session = make_session()
    repository = CostRepository(session)

    repository.save_daily_cost(
        date(2026, 11, 1),
        Decimal("12.5"),
        "USD",
        False,
    )
    session.commit()

    records = repository.get_daily_costs(
        date(2026, 11, 1),
        date(2026, 12, 1),
    )

    assert len(records) == 1
    assert records[0].amount == Decimal("12.5")
    assert records[0].estimated is False
    session.close()


def test_reingestion_updates_existing_daily_cost():
    session = make_session()
    repository = CostRepository(session)
    cost_date = date(2026, 11, 1)

    repository.save_daily_cost(
        cost_date,
        Decimal("10.00"),
        "USD",
        True,
    )
    session.commit()

    repository.save_daily_cost(
        cost_date,
        Decimal("12.5"),
        "USD",
        False,
    )
    session.commit()

    records = session.query(DailyCost).all()

    assert len(records) == 1
    assert records[0].amount == Decimal("12.5")
    assert records[0].estimated is False
    session.close()


def test_service_costs_are_unique_by_date_and_service():
    session = make_session()
    repository = CostRepository(session)
    cost_date = date(2026, 11, 1)

    repository.save_daily_cost(
        cost_date,
        Decimal("12.5"),
        "USD",
        False,
    )
    repository.save_service_cost(
        cost_date,
        "Amazon EC2",
        Decimal("10.00"),
        "USD",
    )
    session.commit()

    repository.save_service_cost(
        cost_date,
        "Amazon EC2",
        Decimal("11.00"),
        "USD",
    )
    session.commit()

    records = session.query(ServiceCost).all()

    assert len(records) == 1
    assert records[0].amount == Decimal("11.00")
    session.close()


def test_database_cost_summary():
    session = make_session()
    repository = CostRepository(session)

    repository.save_daily_cost(
        date(2026, 11, 1),
        Decimal("10.00"),
        "USD",
        False,
    )
    repository.save_daily_cost(
        date(2026, 11, 2),
        Decimal("12.5"),
        "USD",
        False,
    )
    session.commit()

    result = CostService(session).get_summary(
        date(2026, 11, 1),
        date(2026, 12, 1),
        "MONTHLY",
    )

    assert result["total_amount"] == "22.5"
    assert result["currency"] == "USD"
    assert len(result["periods"]) == 1
    assert result["periods"][0]["amount"] == "22.5"
    session.close()
