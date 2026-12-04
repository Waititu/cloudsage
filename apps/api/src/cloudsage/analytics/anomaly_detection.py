from decimal import Decimal

from cloudsage.services.analytics_service import money


class AnomalyDetector:
    """Explainable daily-spend anomaly detection using a rolling median."""

    def __init__(
        self,
        minimum_observations: int = 7,
        multiplier: Decimal = Decimal("2"),
        minimum_increase: Decimal = Decimal("0.01"),
    ) -> None:
        if minimum_observations < 2:
            raise ValueError("minimum_observations must be at least 2")
        if multiplier <= 1:
            raise ValueError("multiplier must be greater than 1")
        if minimum_increase < 0:
            raise ValueError("minimum_increase cannot be negative")

        self.minimum_observations = minimum_observations
        self.multiplier = multiplier
        self.minimum_increase = minimum_increase

    @staticmethod
    def _median(values: list[Decimal]) -> Decimal:
        ordered = sorted(values)
        middle = len(ordered) // 2

        if len(ordered) % 2:
            return ordered[middle]

        return (ordered[middle - 1] + ordered[middle]) / Decimal("2")

    def detect(self, records: list[dict]) -> dict:
        grouped: dict[str, list[dict]] = {}

        for record in records:
            grouped.setdefault(record["currency"], []).append(record)

        anomalies = []
        insufficient = []

        for currency, currency_records in sorted(grouped.items()):
            currency_records.sort(key=lambda item: item["date"])
            history: list[Decimal] = []

            for record in currency_records:
                observed = record["amount"]

                if len(history) < self.minimum_observations:
                    insufficient.append(
                        {
                            "date": record["date"].isoformat(),
                            "currency": currency,
                            "observations_available": len(history),
                            "observations_required": self.minimum_observations,
                        }
                    )
                else:
                    baseline = self._median(history[-self.minimum_observations :])
                    increase = observed - baseline

                    if observed >= baseline * self.multiplier and increase >= self.minimum_increase:
                        anomalies.append(
                            {
                                "date": record["date"].isoformat(),
                                "currency": currency,
                                "observed_amount": money(observed),
                                "baseline_amount": money(baseline),
                                "absolute_increase": money(increase),
                                "reason": (
                                    "Daily spend is at least "
                                    f"{money(self.multiplier)}x the preceding "
                                    f"{self.minimum_observations}-observation "
                                    "median and exceeds the minimum increase."
                                ),
                                "estimated": record["estimated"],
                            }
                        )

                history.append(observed)

        return {
            "method": "rolling_median",
            "minimum_observations": self.minimum_observations,
            "multiplier": money(self.multiplier),
            "minimum_increase": money(self.minimum_increase),
            "anomalies": anomalies,
            "insufficient_history": insufficient,
        }
