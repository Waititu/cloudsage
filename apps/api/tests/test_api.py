from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.db.session import get_db
from cloudsage.main import app
from cloudsage.models import DailyCost, ServiceCost


@pytest.fixture
def test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(test_session):
    def override_get_db():
        yield test_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_readiness(client):
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_cost_summary(client, test_session):
    test_session.add(
        DailyCost(
            cost_date=date(2026, 11, 1),
            amount=Decimal("12.5"),
            currency="USD",
            estimated=False,
        )
    )
    test_session.commit()

    response = client.get(
        "/api/v1/costs/summary",
        params={
            "start_date": "2026-11-01",
            "end_date": "2026-12-01",
            "granularity": "MONTHLY",
        },
    )

    assert response.status_code == 200
    assert response.json()["total_amount"] == "12.5"


def test_invalid_date_range(client):
    response = client.get(
        "/api/v1/costs/summary",
        params={
            "start_date": "2026-12-01",
            "end_date": "2026-11-01",
        },
    )

    assert response.status_code == 422


def test_invalid_date_format(client):
    response = client.get(
        "/api/v1/costs/summary",
        params={
            "start_date": "not-a-date",
            "end_date": "2026-12-01",
        },
    )

    assert response.status_code == 422


def test_service_breakdown(client, test_session):
    test_session.add(
        DailyCost(
            cost_date=date(2026, 11, 1),
            amount=Decimal("12.5"),
            currency="USD",
            estimated=False,
        )
    )
    test_session.add(
        ServiceCost(
            cost_date=date(2026, 11, 1),
            service="Amazon EC2",
            amount=Decimal("12.5"),
            currency="USD",
        )
    )
    test_session.commit()

    response = client.get(
        "/api/v1/costs/services",
        params={
            "start_date": "2026-11-01",
            "end_date": "2026-12-01",
        },
    )

    assert response.status_code == 200
    assert response.json()["services"][0]["service"] == "Amazon EC2"
    assert response.json()["services"][0]["amount"] == "12.5"
