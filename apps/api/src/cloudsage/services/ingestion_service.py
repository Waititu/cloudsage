from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from cloudsage.aws.cost_explorer import CostExplorerClient
from cloudsage.repositories.cost_repository import CostRepository


class IngestionService:
    def __init__(
        self,
        client: CostExplorerClient,
        session: Session,
    ) -> None:
        self.client = client
        self.repository = CostRepository(session)
        self.session = session

    def ingest(
        self,
        start_date: date,
        end_date: date,
    ) -> dict:
        if start_date >= end_date:
            raise ValueError("start_date must be earlier than end_date")

        response = self.client.get_cost_and_usage(
            start_date.isoformat(),
            end_date.isoformat(),
            "DAILY",
            group_by_service=True,
        )

        days_processed = 0
        service_records = 0

        try:
            for result in response.get("ResultsByTime", []):
                cost_date = date.fromisoformat(result["TimePeriod"]["Start"])
                groups = result.get("Groups", [])
                total_metric = result.get("Total", {}).get("UnblendedCost")

                if total_metric is not None:
                    total_amount = Decimal(total_metric["Amount"])
                    currency = total_metric["Unit"]
                else:
                    group_metrics = [group["Metrics"]["UnblendedCost"] for group in groups]
                    if not group_metrics:
                        continue

                    currencies = {metric["Unit"] for metric in group_metrics}
                    if len(currencies) != 1:
                        raise ValueError(f"Inconsistent currencies for {cost_date}: {currencies}")

                    total_amount = sum(
                        (Decimal(metric["Amount"]) for metric in group_metrics),
                        Decimal("0"),
                    )
                    currency = group_metrics[0]["Unit"]

                estimated = result.get("Estimated", False)
                self.repository.save_daily_cost(
                    cost_date=cost_date,
                    amount=total_amount,
                    currency=currency,
                    estimated=estimated,
                )
                for group in groups:
                    service = group["Keys"][0]
                    metric = group["Metrics"]["UnblendedCost"]

                    self.repository.save_service_cost(
                        cost_date=cost_date,
                        service=service,
                        amount=Decimal(metric["Amount"]),
                        currency=metric["Unit"],
                    )
                    service_records += 1

                days_processed += 1

            self.session.commit()

        except Exception:
            self.session.rollback()
            raise

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "days_processed": days_processed,
            "service_records_processed": service_records,
        }
