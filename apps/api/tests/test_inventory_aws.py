from datetime import UTC, datetime

from cloudsage.aws.inventory import InventoryAWSClient, json_value, tag_map


class FakePaginator:
    def __init__(self, pages):
        self.pages = pages

    def paginate(self, **kwargs):
        return iter(self.pages)


class FakeEC2:
    def __init__(self):
        self.pages = {}

    def get_paginator(self, operation):
        return FakePaginator(self.pages[operation])

    def describe_addresses(self):
        return {
            "Addresses": [
                {
                    "AllocationId": "eipalloc-123",
                    "PublicIp": "203.0.113.10",
                },
                {
                    "AllocationId": "eipalloc-456",
                    "AssociationId": "eipassoc-456",
                    "PublicIp": "203.0.113.11",
                },
            ]
        }


class FakeSession:
    def __init__(self, clients):
        self.clients = clients

    def client(self, service, region_name=None):
        return self.clients[service]


def test_json_value_converts_datetime():
    value = datetime(2026, 12, 4, tzinfo=UTC)
    assert json_value(value) == "2026-12-04T00:00:00+00:00"


def test_tag_map_handles_missing_tags():
    assert tag_map(None) == {}
    assert tag_map([{"Key": "Name", "Value": "test"}]) == {"Name": "test"}


def test_collect_elastic_ips_distinguishes_association():
    client = InventoryAWSClient.__new__(InventoryAWSClient)
    client.session = FakeSession({"ec2": FakeEC2()})

    results = client.collect_elastic_ips("us-east-1")

    assert len(results) == 2
    assert results[0]["lifecycle_state"] == "unassociated"
    assert results[1]["lifecycle_state"] == "associated"


def test_collect_ebs_snapshots_only_requests_owned_snapshots():
    class SnapshotEC2:
        def __init__(self):
            self.owner_ids = None

        def get_paginator(self, operation):
            assert operation == "describe_snapshots"
            return self

        def paginate(self, **kwargs):
            self.owner_ids = kwargs.get("OwnerIds")
            return iter(
                [
                    {
                        "Snapshots": [
                            {
                                "SnapshotId": "snap-123",
                                "VolumeId": "vol-123",
                                "VolumeSize": 20,
                                "State": "completed",
                            }
                        ]
                    }
                ]
            )

    ec2 = SnapshotEC2()
    client = InventoryAWSClient.__new__(InventoryAWSClient)
    client.session = FakeSession({"ec2": ec2})

    results = client.collect_ebs_snapshots("us-east-1")

    assert ec2.owner_ids == ["self"]
    assert results[0]["resource_id"] == "snap-123"
    assert results[0]["attributes"]["volume_id"] == "vol-123"


def test_collect_rejects_unknown_resource_type():
    client = InventoryAWSClient.__new__(InventoryAWSClient)
    client.session = FakeSession({})

    try:
        client.collect("unknown_resource", "us-east-1")
    except ValueError as exc:
        assert "unsupported resource type" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
