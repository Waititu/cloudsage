"""Create monthly budgets."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monthly_budgets",
        sa.Column("budget_month", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount", sa.Numeric(20, 10), nullable=False),
        sa.Column(
            "warning_threshold",
            sa.Numeric(5, 4),
            nullable=False,
            server_default="0.80",
        ),
        sa.Column(
            "critical_threshold",
            sa.Numeric(5, 4),
            nullable=False,
            server_default="1.00",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("budget_month", "currency"),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_monthly_budgets_amount_positive",
        ),
        sa.CheckConstraint(
            "warning_threshold > 0 AND warning_threshold < critical_threshold",
            name="ck_monthly_budgets_threshold_order",
        ),
        sa.CheckConstraint(
            "critical_threshold <= 2",
            name="ck_monthly_budgets_critical_max",
        ),
    )


def downgrade() -> None:
    op.drop_table("monthly_budgets")
