from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from cloudsage.config import get_settings

RESOURCE_TYPES = (
    "ec2_instance",
    "ebs_volume",
    "ebs_snapshot",
    "elastic_ip",
    "nat_gateway",
    "rds_instance",
    "s3_bucket",
)


def json_value(value: Any) -> Any:
    """Convert AWS response values into JSON-safe values."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def tag_map(tags: list[dict] | None) -> dict[str, str]:
    return {
        str(tag["Key"]): str(tag.get("Value", ""))
        for tag in (tags or [])
        if tag.get("Key") is not None
    }


def resource(
    *,
    resource_type: str,
    resource_id: str,
    region: str,
    lifecycle_state: str | None,
    name: str | None,
    attributes: dict,
    tags: dict | None = None,
) -> dict:
    return {
        "resource_type": resource_type,
        "resource_id": resource_id,
        "region": region,
        "lifecycle_state": lifecycle_state,
        "name": name,
        "attributes": json_value(attributes),
        "tags": tags or {},
    }


class InventoryAWSClient:
    """Read-only AWS discovery client."""

    def __init__(self, session=None) -> None:
        settings = get_settings()
        self.session = session or boto3.Session(
            profile_name=settings.aws_profile or None,
            region_name=settings.aws_region,
        )

    def get_account_id(self) -> str:
        identity = self.session.client("sts").get_caller_identity()
        return identity["Account"]

    def get_enabled_regions(self) -> list[str]:
        client = self.session.client("ec2", region_name=get_settings().aws_region)
        response = client.describe_regions(AllRegions=False)
        return sorted(region["RegionName"] for region in response.get("Regions", []))

    def _client(self, service: str, region: str):
        return self.session.client(service, region_name=region)

    def collect_ec2_instances(self, region: str) -> list[dict]:
        client = self._client("ec2", region)
        results = []

        for page in client.get_paginator("describe_instances").paginate():
            for reservation in page.get("Reservations", []):
                for item in reservation.get("Instances", []):
                    instance_id = item["InstanceId"]
                    state = item.get("State", {}).get("Name")
                    name = next(
                        (
                            tag.get("Value")
                            for tag in item.get("Tags", [])
                            if tag.get("Key") == "Name"
                        ),
                        None,
                    )
                    results.append(
                        resource(
                            resource_type="ec2_instance",
                            resource_id=instance_id,
                            region=region,
                            lifecycle_state=state,
                            name=name,
                            attributes={
                                "instance_type": item.get("InstanceType"),
                                "launch_time": item.get("LaunchTime"),
                                "vpc_id": item.get("VpcId"),
                                "subnet_id": item.get("SubnetId"),
                                "private_ip": item.get("PrivateIpAddress"),
                                "public_ip": item.get("PublicIpAddress"),
                                "architecture": item.get("Architecture"),
                                "root_device_type": item.get("RootDeviceType"),
                                "monitoring_state": item.get("Monitoring", {}).get("State"),
                            },
                            tags=tag_map(item.get("Tags")),
                        )
                    )
        return results

    def collect_ebs_volumes(self, region: str) -> list[dict]:
        client = self._client("ec2", region)
        results = []

        for page in client.get_paginator("describe_volumes").paginate():
            for item in page.get("Volumes", []):
                volume_id = item["VolumeId"]
                attachments = item.get("Attachments", [])
                results.append(
                    resource(
                        resource_type="ebs_volume",
                        resource_id=volume_id,
                        region=region,
                        lifecycle_state=item.get("State"),
                        name=next(
                            (
                                tag.get("Value")
                                for tag in item.get("Tags", [])
                                if tag.get("Key") == "Name"
                            ),
                            None,
                        ),
                        attributes={
                            "size_gib": item.get("Size"),
                            "volume_type": item.get("VolumeType"),
                            "iops": item.get("Iops"),
                            "throughput": item.get("Throughput"),
                            "encrypted": item.get("Encrypted"),
                            "availability_zone": item.get("AvailabilityZone"),
                            "created_at": item.get("CreateTime"),
                            "attachments": [
                                {
                                    "instance_id": attachment.get("InstanceId"),
                                    "state": attachment.get("State"),
                                    "device": attachment.get("Device"),
                                }
                                for attachment in attachments
                            ],
                            "attachment_count": len(attachments),
                        },
                        tags=tag_map(item.get("Tags")),
                    )
                )
        return results

    def collect_ebs_snapshots(self, region: str) -> list[dict]:
        client = self._client("ec2", region)
        results = []

        for page in client.get_paginator("describe_snapshots").paginate(
            OwnerIds=["self"],
        ):
            for item in page.get("Snapshots", []):
                snapshot_id = item["SnapshotId"]
                results.append(
                    resource(
                        resource_type="ebs_snapshot",
                        resource_id=snapshot_id,
                        region=region,
                        lifecycle_state=item.get("State"),
                        name=None,
                        attributes={
                            "volume_id": item.get("VolumeId"),
                            "volume_size_gib": item.get("VolumeSize"),
                            "started_at": item.get("StartTime"),
                            "description": item.get("Description"),
                            "encrypted": item.get("Encrypted"),
                            "storage_tier": item.get("StorageTier"),
                            "progress": item.get("Progress"),
                        },
                        tags=tag_map(item.get("Tags")),
                    )
                )
        return results

    def collect_elastic_ips(self, region: str) -> list[dict]:
        client = self._client("ec2", region)
        response = client.describe_addresses()
        results = []

        for item in response.get("Addresses", []):
            allocation_id = item.get("AllocationId") or item.get("PublicIp")
            results.append(
                resource(
                    resource_type="elastic_ip",
                    resource_id=allocation_id,
                    region=region,
                    lifecycle_state=("associated" if item.get("AssociationId") else "unassociated"),
                    name=None,
                    attributes={
                        "public_ip": item.get("PublicIp"),
                        "allocation_id": item.get("AllocationId"),
                        "association_id": item.get("AssociationId"),
                        "instance_id": item.get("InstanceId"),
                        "network_interface_id": item.get("NetworkInterfaceId"),
                        "network_interface_owner_id": item.get("NetworkInterfaceOwnerId"),
                        "domain": item.get("Domain"),
                    },
                    tags=tag_map(item.get("Tags")),
                )
            )
        return results

    def collect_nat_gateways(self, region: str) -> list[dict]:
        client = self._client("ec2", region)
        results = []

        for page in client.get_paginator("describe_nat_gateways").paginate():
            for item in page.get("NatGateways", []):
                nat_id = item["NatGatewayId"]
                results.append(
                    resource(
                        resource_type="nat_gateway",
                        resource_id=nat_id,
                        region=region,
                        lifecycle_state=item.get("State"),
                        name=None,
                        attributes={
                            "vpc_id": item.get("VpcId"),
                            "subnet_id": item.get("SubnetId"),
                            "connectivity_type": item.get("ConnectivityType"),
                            "created_at": item.get("CreateTime"),
                            "deleted_at": item.get("DeleteTime"),
                            "failure_code": item.get("FailureCode"),
                            "addresses": [
                                {
                                    "allocation_id": address.get("AllocationId"),
                                    "public_ip": address.get("PublicIp"),
                                    "private_ip": address.get("PrivateIp"),
                                    "network_interface_id": address.get("NetworkInterfaceId"),
                                }
                                for address in item.get("NatGatewayAddresses", [])
                            ],
                        },
                    )
                )
        return results

    def collect_rds_instances(self, region: str) -> list[dict]:
        client = self._client("rds", region)
        results = []

        for page in client.get_paginator("describe_db_instances").paginate():
            for item in page.get("DBInstances", []):
                db_id = item["DBInstanceIdentifier"]
                results.append(
                    resource(
                        resource_type="rds_instance",
                        resource_id=db_id,
                        region=region,
                        lifecycle_state=item.get("DBInstanceStatus"),
                        name=db_id,
                        attributes={
                            "engine": item.get("Engine"),
                            "engine_version": item.get("EngineVersion"),
                            "instance_class": item.get("DBInstanceClass"),
                            "allocated_storage_gib": item.get("AllocatedStorage"),
                            "storage_type": item.get("StorageType"),
                            "multi_az": item.get("MultiAZ"),
                            "publicly_accessible": item.get("PubliclyAccessible"),
                            "availability_zone": item.get("AvailabilityZone"),
                            "backup_retention_days": item.get("BackupRetentionPeriod"),
                            "endpoint_address": (item.get("Endpoint", {}).get("Address")),
                            "created_at": item.get("InstanceCreateTime"),
                        },
                        tags={},
                    )
                )
        return results

    def collect_s3_buckets(self) -> list[dict]:
        client = self.session.client("s3")
        response = client.list_buckets()
        results = []

        for item in response.get("Buckets", []):
            bucket_name = item["Name"]

            location_response = client.get_bucket_location(
                Bucket=bucket_name,
            )
            bucket_region = location_response.get("LocationConstraint") or "us-east-1"

            attributes = {
                "created_at": item.get("CreationDate"),
                "bucket_region": bucket_region,
            }

            # These are configuration reads, not object enumeration.
            # Missing optional configurations are recorded explicitly.
            for label, operation in (
                ("versioning", "get_bucket_versioning"),
                ("encryption", "get_bucket_encryption"),
                ("public_access_block", "get_public_access_block"),
            ):
                try:
                    config = getattr(client, operation)(Bucket=bucket_name)
                    attributes[label] = json_value(config)
                except ClientError as exc:
                    code = exc.response.get("Error", {}).get("Code", "Unknown")
                    if code in {
                        "NoSuchBucket",
                        "NoSuchPublicAccessBlockConfiguration",
                        "ServerSideEncryptionConfigurationNotFoundError",
                    }:
                        attributes[label] = {"configuration": "not_configured"}
                    else:
                        raise

            results.append(
                resource(
                    resource_type="s3_bucket",
                    resource_id=bucket_name,
                    region=bucket_region,
                    lifecycle_state="present",
                    name=bucket_name,
                    attributes=attributes,
                )
            )
        return results

    def collect(
        self,
        resource_type: str,
        region: str,
    ) -> list[dict]:
        collectors: dict[str, Callable[[str], list[dict]]] = {
            "ec2_instance": self.collect_ec2_instances,
            "ebs_volume": self.collect_ebs_volumes,
            "ebs_snapshot": self.collect_ebs_snapshots,
            "elastic_ip": self.collect_elastic_ips,
            "nat_gateway": self.collect_nat_gateways,
            "rds_instance": self.collect_rds_instances,
        }

        if resource_type == "s3_bucket":
            return self.collect_s3_buckets()

        collector = collectors.get(resource_type)
        if collector is None:
            raise ValueError(f"unsupported resource type: {resource_type}")

        return collector(region)


__all__ = ["InventoryAWSClient", "RESOURCE_TYPES", "BotoCoreError", "ClientError"]
