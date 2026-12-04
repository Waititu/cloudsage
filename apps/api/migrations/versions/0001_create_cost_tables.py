"""Create daily and service cost tables."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "daily_costs",
        sa.Column("cost_date", sa.Date(), primary_key=True),
        sa.Column("amount", sa.Numeric(20, 10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("estimated", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "service_costs",
        sa.Column("cost_date", sa.Date(), nullable=False),
        sa.Column("service", sa.String(255), nullable=False),
        sa.Column("amount", sa.Numeric(20, 10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cost_date"],
            ["daily_costs.cost_date"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("cost_date", "service"),
    )

    op.create_index(
        "ix_service_costs_service",
        "service_costs",
        ["service"],
    )


def downgrade() -> None:
    op.drop_index("ix_service_costs_service", table_name="service_costs")
    op.drop_table("service_costs")
    op.drop_table("daily_costs")
