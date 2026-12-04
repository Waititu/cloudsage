from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudsage.models.inventory import CloudResource, InventoryRun, ResourceFinding
from cloudsage.repositories.inventory_repository import InventoryRepository


class FindingsService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = InventoryRepository(session)

    @staticmethod
    def _snapshot_age_days(attributes: dict) -> int | None:
        value = attributes.get("started_at")
        if not value:
            return None

        try:
            started = datetime.fromisoformat(value)
            if started.tzinfo is None:
                started = started.replace(tzinfo=UTC)
            age = datetime.now(UTC) - started.astimezone(UTC)
            return max(age.days, 0)
        except (TypeError, ValueError):
            return None

    def evaluate(self, run_id: str) -> dict:
        run = self.session.get(InventoryRun, run_id)
        if run is None:
            raise ValueError("inventory run not found")

        if run.status not in {"completed", "partial"}:
            raise ValueError("findings require a completed or partial inventory run")

        resources = list(
            self.session.scalars(
                select(CloudResource).where(
                    CloudResource.last_seen_run_id == run_id,
                )
            )
        )

        created = 0
        existing = {
            (finding.finding_key, finding.resource_id)
            for finding in self.session.scalars(
                select(ResourceFinding).where(
                    ResourceFinding.inventory_run_id == run_id,
                )
            )
        }

        for item in resources:
            attributes = item.attributes or {}
            key = None
            category = "cost_optimization"
            severity = "medium"
            confidence = "high"
            title = ""
            description = ""
            evidence = {}

            if (
                item.resource_type == "ebs_volume"
                and item.lifecycle_state == "available"
                and attributes.get("attachment_count", 0) == 0
            ):
                key = "unattached_ebs_volume"
                title = "Unattached EBS volume"
                description = (
                    "This EBS volume is in the available state and has no "
                    "recorded attachments. Confirm that it is not intentionally "
                    "reserved before considering any action."
                )
                evidence = {
                    "state": item.lifecycle_state,
                    "attachment_count": attributes.get("attachment_count", 0),
                    "size_gib": attributes.get("size_gib"),
                    "volume_type": attributes.get("volume_type"),
                }

            elif item.resource_type == "elastic_ip" and item.lifecycle_state == "unassociated":
                key = "unassociated_elastic_ip"
                title = "Unassociated Elastic IP"
                description = (
                    "AWS reports no association for this Elastic IP. Confirm "
                    "that it is not reserved for an upcoming deployment."
                )
                evidence = {
                    "public_ip": attributes.get("public_ip"),
                    "allocation_id": attributes.get("allocation_id"),
                    "association_id": attributes.get("association_id"),
                }

            elif item.resource_type == "ebs_snapshot":
                age_days = self._snapshot_age_days(attributes)
                if age_days is not None and age_days >= 90:
                    key = "old_ebs_snapshot"
                    title = "EBS snapshot older than 90 days"
                    description = (
                        "This snapshot is at least 90 days old. Review its "
                        "retention policy, recovery requirements, and backup "
                        "dependencies before changing it."
                    )
                    evidence = {
                        "age_days": age_days,
                        "volume_id": attributes.get("volume_id"),
                        "volume_size_gib": attributes.get("volume_size_gib"),
                        "started_at": attributes.get("started_at"),
                    }
                    confidence = "medium"

            elif item.resource_type == "ec2_instance" and item.lifecycle_state == "stopped":
                key = "stopped_ec2_instance_review"
                category = "utilization_review"
                severity = "low"
                confidence = "high"
                title = "Stopped EC2 instance"
                description = (
                    "This EC2 instance is stopped. Review its purpose and "
                    "attached storage. A stopped instance is not, by itself, "
                    "proof of avoidable cost."
                )
                evidence = {
                    "instance_type": attributes.get("instance_type"),
                    "launch_time": attributes.get("launch_time"),
                    "root_device_type": attributes.get("root_device_type"),
                }

            elif item.resource_type == "rds_instance" and item.lifecycle_state == "stopped":
                key = "stopped_rds_instance_review"
                category = "utilization_review"
                severity = "low"
                confidence = "high"
                title = "Stopped RDS instance"
                description = (
                    "This RDS instance is stopped. Review storage, backup, "
                    "retention, and restart requirements. Stopped status does "
                    "not prove that all associated costs have ceased."
                )
                evidence = {
                    "engine": attributes.get("engine"),
                    "instance_class": attributes.get("instance_class"),
                    "allocated_storage_gib": attributes.get("allocated_storage_gib"),
                    "backup_retention_days": attributes.get("backup_retention_days"),
                }

            elif item.resource_type == "s3_bucket":
                public_access = attributes.get("public_access_block")
                if isinstance(public_access, dict) and (
                    public_access.get("configuration") == "not_configured"
                ):
                    key = "s3_public_access_block_review"
                    category = "security_review"
                    severity = "medium"
                    confidence = "medium"
                    title = "S3 public access block not configured"
                    description = (
                        "No bucket-level public access block configuration was "
                        "returned. Review account-level controls, bucket policy, "
                        "access control lists, and intended exposure. This alone "
                        "does not prove that the bucket is publicly accessible."
                    )
                    evidence = {
                        "public_access_block": public_access,
                        "bucket_region": attributes.get("bucket_region"),
                    }

            if key is None or (key, item.id) in existing:
                continue

            self.repository.add_finding(
                inventory_run_id=run_id,
                resource_id=item.id,
                finding_key=key,
                category=category,
                severity=severity,
                confidence=confidence,
                title=title,
                description=description,
                evidence=evidence,
            )
            existing.add((key, item.id))
            created += 1

        self.session.commit()

        return {
            "run_id": run_id,
            "resources_evaluated": len(resources),
            "findings_created": created,
            "status": "completed",
        }

    def list_findings(
        self,
        account_id: str,
        *,
        status: str | None = None,
        severity: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        statement = (
            select(ResourceFinding, CloudResource)
            .join(
                InventoryRun,
                ResourceFinding.inventory_run_id == InventoryRun.id,
            )
            .outerjoin(
                CloudResource,
                ResourceFinding.resource_id == CloudResource.id,
            )
            .where(InventoryRun.account_id == account_id)
        )

        if status:
            statement = statement.where(ResourceFinding.status == status)
        if severity:
            statement = statement.where(ResourceFinding.severity == severity)

        statement = (
            statement.order_by(ResourceFinding.created_at.desc()).limit(limit).offset(offset)
        )

        results = []
        for finding, resource in self.session.execute(statement):
            results.append(
                {
                    "id": finding.id,
                    "inventory_run_id": finding.inventory_run_id,
                    "resource_id": finding.resource_id,
                    "resource_type": (resource.resource_type if resource else None),
                    "aws_resource_id": (resource.resource_id if resource else None),
                    "region": resource.region if resource else None,
                    "finding_key": finding.finding_key,
                    "category": finding.category,
                    "severity": finding.severity,
                    "confidence": finding.confidence,
                    "status": finding.status,
                    "title": finding.title,
                    "description": finding.description,
                    "estimated_monthly_savings": (
                        str(finding.estimated_monthly_savings)
                        if finding.estimated_monthly_savings is not None
                        else None
                    ),
                    "currency": finding.currency,
                    "evidence": finding.evidence,
                    "created_at": finding.created_at,
                }
            )
        return results

    def get_finding(self, finding_id: str) -> dict | None:
        finding = self.session.get(ResourceFinding, finding_id)
        if finding is None:
            return None

        resource = (
            self.session.get(CloudResource, finding.resource_id) if finding.resource_id else None
        )

        return {
            "id": finding.id,
            "inventory_run_id": finding.inventory_run_id,
            "resource_id": finding.resource_id,
            "resource_type": resource.resource_type if resource else None,
            "aws_resource_id": resource.resource_id if resource else None,
            "region": resource.region if resource else None,
            "finding_key": finding.finding_key,
            "category": finding.category,
            "severity": finding.severity,
            "confidence": finding.confidence,
            "status": finding.status,
            "title": finding.title,
            "description": finding.description,
            "estimated_monthly_savings": (
                str(finding.estimated_monthly_savings)
                if finding.estimated_monthly_savings is not None
                else None
            ),
            "currency": finding.currency,
            "evidence": finding.evidence,
            "created_at": finding.created_at,
        }
