from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from cloudsage.db.base import Base


class MonthlyBudget(Base):
    __tablename__ = "monthly_budgets"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_monthly_budgets_amount_positive"),
        CheckConstraint(
            "warning_threshold > 0 AND warning_threshold < critical_threshold",
            name="ck_monthly_budgets_threshold_order",
        ),
        CheckConstraint(
            "critical_threshold <= 2",
            name="ck_monthly_budgets_critical_max",
        ),
    )

    budget_month: Mapped[date] = mapped_column(Date, primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    warning_threshold: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=Decimal("0.80"),
    )
    critical_threshold: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=Decimal("1.00"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
