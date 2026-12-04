"""Support multiple currencies for the same cost date."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _existing_primary_key(table_name: str) -> str:
    inspector = sa.inspect(op.get_bind())
    constraint = inspector.get_pk_constraint(table_name)
    name = constraint.get("name")

    if not name:
        raise RuntimeError(f"Could not identify primary key constraint for {table_name}")

    return name


def _existing_daily_cost_foreign_key() -> str:
    inspector = sa.inspect(op.get_bind())

    for constraint in inspector.get_foreign_keys("service_costs"):
        if (
            constraint.get("constrained_columns") == ["cost_date"]
            and constraint.get("referred_table") == "daily_costs"
        ):
            name = constraint.get("name")
            if name:
                return name

    raise RuntimeError("Could not identify service_costs -> daily_costs foreign key")


def upgrade() -> None:
    connection = op.get_bind()

    mismatches = connection.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM service_costs AS service
            JOIN daily_costs AS daily
              ON daily.cost_date = service.cost_date
            WHERE service.currency <> daily.currency
            """
        )
    ).scalar_one()

    if mismatches:
        raise RuntimeError(
            "Cannot migrate: existing service_costs currencies do not "
            "match their daily_costs parent records."
        )

    op.drop_constraint(
        _existing_daily_cost_foreign_key(),
        "service_costs",
        type_="foreignkey",
    )
    op.drop_constraint(
        _existing_primary_key("service_costs"),
        "service_costs",
        type_="primary",
    )
    op.drop_constraint(
        _existing_primary_key("daily_costs"),
        "daily_costs",
        type_="primary",
    )

    op.create_primary_key(
        "daily_costs_pkey",
        "daily_costs",
        ["cost_date", "currency"],
    )
    op.create_primary_key(
        "service_costs_pkey",
        "service_costs",
        ["cost_date", "currency", "service"],
    )
    op.create_foreign_key(
        "service_costs_cost_date_currency_fkey",
        "service_costs",
        "daily_costs",
        ["cost_date", "currency"],
        ["cost_date", "currency"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    connection = op.get_bind()

    duplicate_daily_dates = connection.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM (
                SELECT cost_date
                FROM daily_costs
                GROUP BY cost_date
                HAVING COUNT(*) > 1
            ) AS duplicates
            """
        )
    ).scalar_one()

    duplicate_service_keys = connection.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM (
                SELECT cost_date, service
                FROM service_costs
                GROUP BY cost_date, service
                HAVING COUNT(*) > 1
            ) AS duplicates
            """
        )
    ).scalar_one()

    if duplicate_daily_dates or duplicate_service_keys:
        raise RuntimeError(
            "Cannot safely downgrade: multiple currencies exist for a "
            "daily date or service/date combination. Preserve the data "
            "and remain on migration 0004."
        )

    op.drop_constraint(
        "service_costs_cost_date_currency_fkey",
        "service_costs",
        type_="foreignkey",
    )
    op.drop_constraint(
        "service_costs_pkey",
        "service_costs",
        type_="primary",
    )
    op.drop_constraint(
        "daily_costs_pkey",
        "daily_costs",
        type_="primary",
    )

    op.create_primary_key(
        "daily_costs_pkey",
        "daily_costs",
        ["cost_date"],
    )
    op.create_primary_key(
        "service_costs_pkey",
        "service_costs",
        ["cost_date", "service"],
    )
    op.create_foreign_key(
        "service_costs_cost_date_fkey",
        "service_costs",
        "daily_costs",
        ["cost_date"],
        ["cost_date"],
        ondelete="CASCADE",
    )
