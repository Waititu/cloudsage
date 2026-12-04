from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy.orm import Session

from cloudsage.aws.inventory import RESOURCE_TYPES, InventoryAWSClient
from cloudsage.config import get_settings
from cloudsage.repositories.inventory_repository import InventoryRepository


class InventoryService:
    def __init__(
        self,
        session: Session,
        aws_client: InventoryAWSClient | None = None,
    ) -> None:
        self.session = session
        self.aws = aws_client or InventoryAWSClient()
        self.repository = InventoryRepository(session)

    def sync(
        self,
        *,
        regions: list[str] | None = None,
        resource_types: list[str] | None = None,
    ) -> dict:
        selected_regions = sorted(set(regions or [get_settings().aws_region]))
        selected_types = list(dict.fromkeys(resource_types or RESOURCE_TYPES))

        if not selected_regions:
            raise ValueError("at least one region is required")
        if not selected_types:
            raise ValueError("at least one resource type is required")

        unsupported = set(selected_types) - set(RESOURCE_TYPES)
        if unsupported:
            raise ValueError(f"unsupported resource types: {', '.join(sorted(unsupported))}")

        account_id = self.aws.get_account_id()

        run = self.repository.create_run(
            account_id=account_id,
            regions=selected_regions,
            resource_types=selected_types,
        )
        self.session.commit()

        counts: dict[str, int] = {}
        errors: list[dict] = []
        successful_collectors = 0
        attempted_collectors = 0

        for resource_type in selected_types:
            collector_regions = ["global"] if resource_type == "s3_bucket" else selected_regions

            for region in collector_regions:
                attempted_collectors += 1
                try:
                    discovered = self.aws.collect(resource_type, region)
                    count = 0

                    for item in discovered:
                        self.repository.upsert_resource(
                            account_id=account_id,
                            region=item["region"],
                            resource_type=item["resource_type"],
                            resource_id=item["resource_id"],
                            run_id=run.id,
                            name=item.get("name"),
                            lifecycle_state=item.get("lifecycle_state"),
                            attributes=item.get("attributes"),
                            tags=item.get("tags"),
                        )
                        count += 1

                    self.session.commit()
                    successful_collectors += 1
                    counts[f"{resource_type}:{region}"] = count

                except (BotoCoreError, ClientError, ValueError) as exc:
                    self.session.rollback()
                    if isinstance(exc, ClientError):
                        error_code = exc.response.get("Error", {}).get("Code", "Unknown")
                    else:
                        error_code = type(exc).__name__

                    errors.append(
                        {
                            "resource_type": resource_type,
                            "region": region,
                            "error_code": error_code,
                            "message": str(exc)[:1000],
                        }
                    )

                except Exception as exc:
                    self.session.rollback()
                    errors.append(
                        {
                            "resource_type": resource_type,
                            "region": region,
                            "error_code": "UnexpectedError",
                            "message": str(exc)[:1000],
                        }
                    )

        if successful_collectors == attempted_collectors:
            status = "completed"
        elif successful_collectors == 0:
            status = "failed"
        else:
            status = "partial"

        self.repository.finish_run(
            run,
            status=status,
            counts=counts,
            errors=errors,
        )
        self.session.commit()

        return {
            "run_id": run.id,
            "account_id": account_id,
            "status": status,
            "regions": selected_regions,
            "resource_types": selected_types,
            "counts": counts,
            "errors": errors,
            "successful_collectors": successful_collectors,
            "attempted_collectors": attempted_collectors,
        }

    def get_run(self, run_id: str) -> dict | None:
        from cloudsage.models.inventory import InventoryRun

        run = self.session.get(InventoryRun, run_id)
        if run is None:
            return None

        return {
            "id": run.id,
            "account_id": run.account_id,
            "regions": run.regions,
            "resource_types": run.resource_types,
            "status": run.status,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "counts": run.counts,
            "errors": run.errors,
        }

    def list_runs(self, account_id: str, limit: int = 20) -> list[dict]:
        return [
            {
                "id": run.id,
                "account_id": run.account_id,
                "regions": run.regions,
                "resource_types": run.resource_types,
                "status": run.status,
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "counts": run.counts,
                "errors": run.errors,
            }
            for run in self.repository.list_runs(account_id, limit)
        ]

    def list_resources(
        self,
        *,
        account_id: str,
        region: str | None = None,
        resource_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        return [
            self._resource_dict(item)
            for item in self.repository.list_resources(
                account_id=account_id,
                region=region,
                resource_type=resource_type,
                limit=limit,
                offset=offset,
            )
        ]

    def get_resource(self, resource_id: str) -> dict | None:
        item = self.repository.get_resource(resource_id)
        return self._resource_dict(item) if item else None

    @staticmethod
    def _resource_dict(item) -> dict:
        return {
            "id": item.id,
            "account_id": item.account_id,
            "region": item.region,
            "resource_type": item.resource_type,
            "resource_id": item.resource_id,
            "name": item.name,
            "lifecycle_state": item.lifecycle_state,
            "inventory_status": item.inventory_status,
            "attributes": item.attributes,
            "tags": item.tags,
            "first_seen_at": item.first_seen_at,
            "last_seen_at": item.last_seen_at,
            "last_seen_run_id": item.last_seen_run_id,
        }

    def get_summary(self, account_id: str) -> dict:
        from sqlalchemy import func, select

        from cloudsage.models.inventory import CloudResource

        rows = self.session.execute(
            select(
                CloudResource.resource_type,
                CloudResource.inventory_status,
                func.count(CloudResource.id),
            )
            .where(CloudResource.account_id == account_id)
            .group_by(
                CloudResource.resource_type,
                CloudResource.inventory_status,
            )
            .order_by(CloudResource.resource_type)
        )

        totals = {}
        total_resources = 0
        for resource_type, status, count in rows:
            totals.setdefault(resource_type, {})[status] = count
            total_resources += count

        return {
            "account_id": account_id,
            "total_resources": total_resources,
            "resources_by_type": totals,
        }
