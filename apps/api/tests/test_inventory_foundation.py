from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.models import CloudResource, InventoryRun, ResourceFinding
from cloudsage.models.cost import DailyCost
from cloudsage.repositories.analytics_repository import AnalyticsRepository
from cloudsage.repositories.inventory_repository import InventoryRepository


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def test_inventory_run_and_resource_upsert():
    session = make_session()
    repository = InventoryRepository(session)

    run = repository.create_run(
        account_id="123456789012",
        regions=["us-east-1"],
        resource_types=["ebs_volume"],
    )
    session.commit()

    first = repository.upsert_resource(
        account_id="123456789012",
        region="us-east-1",
        resource_type="ebs_volume",
        resource_id="vol-123",
        run_id=run.id,
        lifecycle_state="available",
        attributes={"size_gib": 50},
    )
    session.commit()

    resource_id = first.id

    second = repository.upsert_resource(
        account_id="123456789012",
        region="us-east-1",
        resource_type="ebs_volume",
        resource_id="vol-123",
        run_id=run.id,
        lifecycle_state="in-use",
        attributes={"size_gib": 50},
    )
    session.commit()

    assert second.id == resource_id
    assert session.query(CloudResource).count() == 1
    assert second.lifecycle_state == "in-use"
    assert second.inventory_status == "present"

    session.close()


def test_inventory_run_completion_records_partial_errors():
    session = make_session()
    repository = InventoryRepository(session)

    run = repository.create_run(
        account_id="123456789012",
        regions=["us-east-1"],
        resource_types=["ec2_instance"],
    )
    repository.finish_run(
        run,
        status="partial",
        counts={"ec2_instance": 4},
        errors=[{"collector": "ec2_instance", "message": "access denied"}],
    )
    session.commit()

    saved = session.get(InventoryRun, run.id)
    assert saved.status == "partial"
    assert saved.counts["ec2_instance"] == 4
    assert len(saved.errors) == 1
    assert saved.completed_at is not None

    session.close()


def test_inventory_finding_persists_without_savings_estimate():
    session = make_session()
    repository = InventoryRepository(session)

    run = repository.create_run(
        account_id="123456789012",
        regions=["us-east-1"],
        resource_types=["ebs_volume"],
    )
    resource = repository.upsert_resource(
        account_id="123456789012",
        region="us-east-1",
        resource_type="ebs_volume",
        resource_id="vol-123",
        run_id=run.id,
        lifecycle_state="available",
    )
    finding = repository.add_finding(
        inventory_run_id=run.id,
        resource_id=resource.id,
        finding_key="unattached_ebs_volume",
        category="cost_optimization",
        severity="medium",
        confidence="high",
        title="Unattached EBS volume",
        description="This volume is not attached to an instance.",
        evidence={"state": "available"},
    )
    session.commit()

    saved = session.get(ResourceFinding, finding.id)
    assert saved.estimated_monthly_savings is None
    assert saved.currency is None
    assert saved.evidence["state"] == "available"

    session.close()


def test_daily_history_limit_is_applied_per_currency():
    session = make_session()
    start = date(2026, 1, 1)

    for day in range(10):
        current_date = start + timedelta(days=day)
        session.add(
            DailyCost(
                cost_date=current_date,
                amount=Decimal("1.00"),
                currency="USD",
                estimated=False,
            )
        )
        session.add(
            DailyCost(
                cost_date=current_date,
                amount=Decimal("2.00"),
                currency="KES",
                estimated=False,
            )
        )

    session.commit()

    records = AnalyticsRepository(session).daily_totals_before(
        end_date=date(2026, 1, 11),
        limit=7,
    )

    assert len(records) == 14
    assert sum(row["currency"] == "USD" for row in records) == 7
    assert sum(row["currency"] == "KES" for row in records) == 7

    usd_dates = [row["date"] for row in records if row["currency"] == "USD"]
    kes_dates = [row["date"] for row in records if row["currency"] == "KES"]

    assert usd_dates == [start + timedelta(days=day) for day in range(3, 10)]
    assert kes_dates == usd_dates

    session.close()


def test_daily_history_rejects_zero_limit():
    session = make_session()

    try:
        AnalyticsRepository(session).daily_totals_before(
            end_date=date(2026, 1, 1),
            limit=0,
        )
    except ValueError as exc:
        assert "at least 1" in str(exc)
    else:
        raise AssertionError("Expected ValueError")

    session.close()
