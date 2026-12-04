from botocore.exceptions import ClientError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cloudsage.db.base import Base
from cloudsage.models.inventory import CloudResource, InventoryRun
from cloudsage.services.inventory_service import InventoryService


class FakeAWS:
    def __init__(self, failures=None):
        self.failures = failures or {}

    def get_account_id(self):
        return "123456789012"

    def collect(self, resource_type, region):
        if resource_type in self.failures:
            raise self.failures[resource_type]

        return [
            {
                "resource_type": resource_type,
                "resource_id": f"{resource_type}-123",
                "region": region,
                "name": "test-resource",
                "lifecycle_state": "available",
                "attributes": {"test": True},
                "tags": {},
            }
        ]


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    return factory()


def test_sync_persists_resources_and_completed_run():
    session = make_session()
    service = InventoryService(session, FakeAWS())

    result = service.sync(
        regions=["us-east-1"],
        resource_types=["ebs_volume"],
    )

    assert result["status"] == "completed"
    assert result["successful_collectors"] == 1
    assert result["counts"]["ebs_volume:us-east-1"] == 1
    assert session.query(CloudResource).count() == 1

    run = session.get(InventoryRun, result["run_id"])
    assert run.status == "completed"
    session.close()


def test_sync_records_partial_failure_without_losing_success():
    denied = ClientError(
        {
            "Error": {
                "Code": "AccessDenied",
                "Message": "not authorized",
            }
        },
        "DescribeVolumes",
    )
    session = make_session()
    service = InventoryService(
        session,
        FakeAWS(failures={"ebs_volume": denied}),
    )

    result = service.sync(
        regions=["us-east-1"],
        resource_types=["ec2_instance", "ebs_volume"],
    )

    assert result["status"] == "partial"
    assert result["successful_collectors"] == 1
    assert result["attempted_collectors"] == 2
    assert len(result["errors"]) == 1
    assert result["errors"][0]["error_code"] == "AccessDenied"
    assert session.query(CloudResource).count() == 1
    session.close()


def test_sync_failed_run_is_retained():
    session = make_session()
    service = InventoryService(
        session,
        FakeAWS(failures={"ebs_volume": RuntimeError("failure")}),
    )

    result = service.sync(
        regions=["us-east-1"],
        resource_types=["ebs_volume"],
    )

    assert result["status"] == "failed"
    assert session.query(InventoryRun).count() == 1
    assert session.query(CloudResource).count() == 0
    session.close()


def test_s3_is_collected_once_for_multiple_regions():
    class S3AWS(FakeAWS):
        def __init__(self):
            super().__init__()
            self.calls = []

        def collect(self, resource_type, region):
            self.calls.append((resource_type, region))
            return [
                {
                    "resource_type": "s3_bucket",
                    "resource_id": "example-bucket",
                    "region": "us-east-1",
                    "name": "example-bucket",
                    "lifecycle_state": "present",
                    "attributes": {},
                    "tags": {},
                }
            ]

    aws = S3AWS()
    session = make_session()

    result = InventoryService(session, aws).sync(
        regions=["us-east-1", "eu-west-1"],
        resource_types=["s3_bucket"],
    )

    assert result["status"] == "completed"
    assert aws.calls == [("s3_bucket", "global")]
    assert session.query(CloudResource).count() == 1
    session.close()
