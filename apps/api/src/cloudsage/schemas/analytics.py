from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Currency = Annotated[str, Field(min_length=3, max_length=3)]
PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=20, decimal_places=10)]
Threshold = Annotated[Decimal, Field(gt=0, le=2, max_digits=5, decimal_places=4)]


class MonthlyBudgetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_month: date
    currency: Currency
    amount: PositiveAmount
    warning_threshold: Threshold = Decimal("0.80")
    critical_threshold: Threshold = Decimal("1.00")

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        value = value.upper()
        if not value.isascii() or not value.isalpha():
            raise ValueError("currency must contain three ASCII alphabetic characters")
        return value

    @field_validator("budget_month")
    @classmethod
    def first_day_of_month(cls, value: date) -> date:
        if value.day != 1:
            raise ValueError("budget_month must be the first day of a month")
        return value

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.warning_threshold >= self.critical_threshold:
            raise ValueError("warning_threshold must be less than critical_threshold")
        return self
