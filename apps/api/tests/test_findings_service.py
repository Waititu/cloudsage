from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.models.inventory import CloudResource, InventoryRun, ResourceFinding
from cloudsage.services.findings_service import FindingsService


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def add_run(session, status="completed"):
    run = InventoryRun(
        id="run-123",
        account_id="123456789012",
        regions=["us-east-1"],
        resource_types=["ebs_volume", "elastic_ip", "ec2_instance"],
        status=status,
        counts={},
        errors=[],
    )
    session.add(run)
    session.commit()
    return run


def add_resource(
    session,
    *,
    resource_id,
    resource_type,
    state,
    attributes,
):
    item = CloudResource(
        id=f"db-{resource_id}",
        account_id="123456789012",
        region="us-east-1",
        resource_type=resource_type,
        resource_id=resource_id,
        lifecycle_state=state,
        inventory_status="present",
        attributes=attributes,
        tags={},
        last_seen_run_id="run-123",
    )
    session.add(item)
    session.commit()
    return item


def test_unattached_volume_creates_review_finding_without_savings():
    session = make_session()
    add_run(session)
    add_resource(
        session,
        resource_id="vol-123",
        resource_type="ebs_volume",
        state="available",
        attributes={
            "attachment_count": 0,
            "size_gib": 100,
            "volume_type": "gp3",
        },
    )

    result = FindingsService(session).evaluate("run-123")

    finding = session.query(ResourceFinding).one()
    assert result["findings_created"] == 1
    assert finding.finding_key == "unattached_ebs_volume"
    assert finding.estimated_monthly_savings is None
    assert finding.currency is None

    session.close()


def test_unassociated_eip_creates_finding():
    session = make_session()
    add_run(session)
    add_resource(
        session,
        resource_id="eipalloc-123",
        resource_type="elastic_ip",
        state="unassociated",
        attributes={
            "public_ip": "203.0.113.10",
            "association_id": None,
        },
    )

    FindingsService(session).evaluate("run-123")

    finding = session.query(ResourceFinding).one()
    assert finding.finding_key == "unassociated_elastic_ip"

    session.close()


def test_stopped_instance_is_informational_review():
    session = make_session()
    add_run(session)
    add_resource(
        session,
        resource_id="i-123",
        resource_type="ec2_instance",
        state="stopped",
        attributes={"instance_type": "t3.micro"},
    )

    FindingsService(session).evaluate("run-123")

    finding = session.query(ResourceFinding).one()
    assert finding.finding_key == "stopped_ec2_instance_review"
    assert finding.category == "utilization_review"
    assert finding.severity == "low"

    session.close()


def test_old_snapshot_creates_retention_review():
    session = make_session()
    add_run(session)
    started = datetime.now(UTC) - timedelta(days=120)
    add_resource(
        session,
        resource_id="snap-123",
        resource_type="ebs_snapshot",
        state="completed",
        attributes={
            "started_at": started.isoformat(),
            "volume_id": "vol-deleted",
            "volume_size_gib": 50,
        },
    )

    FindingsService(session).evaluate("run-123")

    finding = session.query(ResourceFinding).one()
    assert finding.finding_key == "old_ebs_snapshot"
    assert finding.evidence["age_days"] >= 120

    session.close()


def test_findings_evaluation_is_idempotent_for_a_run():
    session = make_session()
    add_run(session)
    add_resource(
        session,
        resource_id="vol-123",
        resource_type="ebs_volume",
        state="available",
        attributes={"attachment_count": 0},
    )

    service = FindingsService(session)
    first = service.evaluate("run-123")
    second = service.evaluate("run-123")

    assert first["findings_created"] == 1
    assert second["findings_created"] == 0
    assert session.query(ResourceFinding).count() == 1

    session.close()


def test_findings_require_a_completed_or_partial_run():
    session = make_session()
    add_run(session, status="failed")

    try:
        FindingsService(session).evaluate("run-123")
    except ValueError as exc:
        assert "completed or partial" in str(exc)
    else:
        raise AssertionError("Expected ValueError")

    session.close()
