from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from cloudsage.db.base import Base


class InventoryRun(Base):
    __tablename__ = "inventory_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(12), nullable=False)
    regions: Mapped[list] = mapped_column(JSON, nullable=False)
    resource_types: Mapped[list] = mapped_column(JSON, nullable=False)

    status: Mapped[str] = mapped_column(String(24), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    counts: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    errors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    __table_args__ = (
        Index("ix_inventory_runs_account_started", "account_id", "started_at"),
        Index("ix_inventory_runs_status", "status"),
    )


class CloudResource(Base):
    __tablename__ = "cloud_resources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)

    account_id: Mapped[str] = mapped_column(String(12), nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)

    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lifecycle_state: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    inventory_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="present",
    )

    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    tags: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen_run_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("inventory_runs.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "region",
            "resource_type",
            "resource_id",
            name="uq_cloud_resources_identity",
        ),
        Index(
            "ix_cloud_resources_account_region",
            "account_id",
            "region",
        ),
        Index(
            "ix_cloud_resources_type_state",
            "resource_type",
            "lifecycle_state",
        ),
        Index("ix_cloud_resources_last_seen", "last_seen_at"),
    )


class ResourceFinding(Base):
    __tablename__ = "resource_findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)

    inventory_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("inventory_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    resource_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("cloud_resources.id", ondelete="SET NULL"),
        nullable=True,
    )

    finding_key: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    confidence: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="open",
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False)

    estimated_monthly_savings: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10),
        nullable=True,
    )
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)

    evidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "inventory_run_id",
            "finding_key",
            "resource_id",
            name="uq_resource_findings_run_key_resource",
        ),
        Index("ix_resource_findings_status", "status"),
        Index("ix_resource_findings_severity", "severity"),
        Index("ix_resource_findings_resource", "resource_id"),
    )
