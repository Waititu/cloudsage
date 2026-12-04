from collections import defaultdict
from decimal import Decimal


def normalize_cost_response(response: dict) -> dict:
    periods = []
    total = Decimal("0")
    currency = "USD"
    estimated = False

    for result in response.get("ResultsByTime", []):
        amount = Decimal("0")

        metric = result.get("Total", {}).get("UnblendedCost")

        if metric:
            amount = Decimal(metric["Amount"])
            currency = metric["Unit"]

        total += amount

        periods.append(
            {
                "start": result["TimePeriod"]["Start"],
                "end": result["TimePeriod"]["End"],
                "amount": str(amount),
                "estimated": result.get("Estimated", False),
            }
        )

        estimated = estimated or result.get("Estimated", False)

    return {
        "total_amount": str(total),
        "currency": currency,
        "estimated": estimated,
        "periods": periods,
    }


def aggregate_services(response: dict) -> list[dict]:
    services = defaultdict(Decimal)
    currency = "USD"

    for result in response.get("ResultsByTime", []):
        for group in result.get("Groups", []):
            service = group["Keys"][0]
            metric = group["Metrics"]["UnblendedCost"]

            services[service] += Decimal(metric["Amount"])
            currency = metric["Unit"]

    return [
        {
            "service": service,
            "amount": str(amount),
            "currency": currency,
        }
        for service, amount in sorted(
            services.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    ]
