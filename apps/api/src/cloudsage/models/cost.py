from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from cloudsage.db.base import Base


class DailyCost(Base):
    __tablename__ = "daily_costs"

    cost_date: Mapped[date] = mapped_column(Date, primary_key=True)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 10),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
    )
    estimated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ServiceCost(Base):
    __tablename__ = "service_costs"

    cost_date: Mapped[date] = mapped_column(
        Date,
        ForeignKey("daily_costs.cost_date", ondelete="CASCADE"),
        primary_key=True,
    )
    service: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 10),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
