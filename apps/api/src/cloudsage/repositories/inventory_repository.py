from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudsage.models.inventory import CloudResource, InventoryRun, ResourceFinding


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_run(
        self,
        account_id: str,
        regions: list[str],
        resource_types: list[str],
    ) -> InventoryRun:
        run = InventoryRun(
            id=str(uuid4()),
            account_id=account_id,
            regions=regions,
            resource_types=resource_types,
            status="running",
            counts={},
            errors=[],
        )
        self.session.add(run)
        self.session.flush()
        return run

    def finish_run(
        self,
        run: InventoryRun,
        status: str,
        counts: dict,
        errors: list[dict],
    ) -> None:
        if status not in {"completed", "partial", "failed"}:
            raise ValueError("invalid inventory run status")

        run.status = status
        run.counts = counts
        run.errors = errors
        run.completed_at = datetime.now(UTC)
        self.session.flush()

    def upsert_resource(
        self,
        *,
        account_id: str,
        region: str,
        resource_type: str,
        resource_id: str,
        run_id: str,
        name: str | None = None,
        lifecycle_state: str | None = None,
        attributes: dict | None = None,
        tags: dict | None = None,
    ) -> CloudResource:
        statement = select(CloudResource).where(
            CloudResource.account_id == account_id,
            CloudResource.region == region,
            CloudResource.resource_type == resource_type,
            CloudResource.resource_id == resource_id,
        )
        resource = self.session.scalar(statement)
        now = datetime.now(UTC)

        if resource is None:
            resource = CloudResource(
                id=str(uuid4()),
                account_id=account_id,
                region=region,
                resource_type=resource_type,
                resource_id=resource_id,
                first_seen_at=now,
            )
            self.session.add(resource)

        resource.name = name
        resource.lifecycle_state = lifecycle_state
        resource.inventory_status = "present"
        resource.attributes = attributes or {}
        resource.tags = tags or {}
        resource.last_seen_at = now
        resource.last_seen_run_id = run_id
        self.session.flush()
        return resource

    def list_resources(
        self,
        *,
        account_id: str,
        region: str | None = None,
        resource_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[CloudResource]:
        statement = select(CloudResource).where(
            CloudResource.account_id == account_id,
        )
        if region:
            statement = statement.where(CloudResource.region == region)
        if resource_type:
            statement = statement.where(
                CloudResource.resource_type == resource_type,
            )

        statement = (
            statement.order_by(
                CloudResource.resource_type,
                CloudResource.resource_id,
            )
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement))

    def get_resource(self, resource_id: str) -> CloudResource | None:
        return self.session.get(CloudResource, resource_id)

    def list_runs(
        self,
        account_id: str,
        limit: int = 20,
    ) -> list[InventoryRun]:
        statement = (
            select(InventoryRun)
            .where(InventoryRun.account_id == account_id)
            .order_by(InventoryRun.started_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def add_finding(
        self,
        *,
        inventory_run_id: str,
        resource_id: str | None,
        finding_key: str,
        category: str,
        severity: str,
        confidence: str,
        title: str,
        description: str,
        evidence: dict,
        estimated_monthly_savings=None,
        currency: str | None = None,
    ) -> ResourceFinding:
        finding = ResourceFinding(
            id=str(uuid4()),
            inventory_run_id=inventory_run_id,
            resource_id=resource_id,
            finding_key=finding_key,
            category=category,
            severity=severity,
            confidence=confidence,
            title=title,
            description=description,
            evidence=evidence,
            estimated_monthly_savings=estimated_monthly_savings,
            currency=currency,
        )
        self.session.add(finding)
        self.session.flush()
        return finding
