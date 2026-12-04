"""Create AWS inventory and resource findings tables."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(12), nullable=False),
        sa.Column("regions", sa.JSON(), nullable=False),
        sa.Column("resource_types", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_inventory_runs_account_started",
        "inventory_runs",
        ["account_id", "started_at"],
    )
    op.create_index(
        "ix_inventory_runs_status",
        "inventory_runs",
        ["status"],
    )

    op.create_table(
        "cloud_resources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(12), nullable=False),
        sa.Column("region", sa.String(32), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("lifecycle_state", sa.String(64), nullable=True),
        sa.Column(
            "inventory_status",
            sa.String(24),
            nullable=False,
            server_default="present",
        ),
        sa.Column("attributes", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_seen_run_id",
            sa.String(36),
            sa.ForeignKey("inventory_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.UniqueConstraint(
            "account_id",
            "region",
            "resource_type",
            "resource_id",
            name="uq_cloud_resources_identity",
        ),
    )
    op.create_index(
        "ix_cloud_resources_account_region",
        "cloud_resources",
        ["account_id", "region"],
    )
    op.create_index(
        "ix_cloud_resources_type_state",
        "cloud_resources",
        ["resource_type", "lifecycle_state"],
    )
    op.create_index(
        "ix_cloud_resources_last_seen",
        "cloud_resources",
        ["last_seen_at"],
    )

    op.create_table(
        "resource_findings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "inventory_run_id",
            sa.String(36),
            sa.ForeignKey("inventory_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "resource_id",
            sa.String(36),
            sa.ForeignKey("cloud_resources.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("finding_key", sa.String(128), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False),
        sa.Column("confidence", sa.String(24), nullable=False),
        sa.Column(
            "status",
            sa.String(24),
            nullable=False,
            server_default="open",
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("estimated_monthly_savings", sa.Numeric(20, 10), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "inventory_run_id",
            "finding_key",
            "resource_id",
            name="uq_resource_findings_run_key_resource",
        ),
    )
    op.create_index(
        "ix_resource_findings_status",
        "resource_findings",
        ["status"],
    )
    op.create_index(
        "ix_resource_findings_severity",
        "resource_findings",
        ["severity"],
    )
    op.create_index(
        "ix_resource_findings_resource",
        "resource_findings",
        ["resource_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_resource_findings_resource", table_name="resource_findings")
    op.drop_index("ix_resource_findings_severity", table_name="resource_findings")
    op.drop_index("ix_resource_findings_status", table_name="resource_findings")
    op.drop_table("resource_findings")

    op.drop_index("ix_cloud_resources_last_seen", table_name="cloud_resources")
    op.drop_index("ix_cloud_resources_type_state", table_name="cloud_resources")
    op.drop_index("ix_cloud_resources_account_region", table_name="cloud_resources")
    op.drop_table("cloud_resources")

    op.drop_index("ix_inventory_runs_status", table_name="inventory_runs")
    op.drop_index("ix_inventory_runs_account_started", table_name="inventory_runs")
    op.drop_table("inventory_runs")
