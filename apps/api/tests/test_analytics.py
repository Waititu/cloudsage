from decimal import Decimal

from cloudsage.analytics.costs import (
    aggregate_services,
    normalize_cost_response,
)


def sample_response():
    return {
        "ResultsByTime": [
            {
                "TimePeriod": {
                    "Start": "2026-11-01",
                    "End": "2026-12-01",
                },
                "Total": {
                    "UnblendedCost": {
                        "Amount": "12.50",
                        "Unit": "USD",
                    }
                },
                "Groups": [
                    {
                        "Keys": ["Amazon EC2"],
                        "Metrics": {
                            "UnblendedCost": {
                                "Amount": "10.00",
                                "Unit": "USD",
                            }
                        },
                    },
                    {
                        "Keys": ["Amazon S3"],
                        "Metrics": {
                            "UnblendedCost": {
                                "Amount": "2.50",
                                "Unit": "USD",
                            }
                        },
                    },
                ],
                "Estimated": False,
            }
        ]
    }


def test_normalize_cost_response():
    result = normalize_cost_response(sample_response())

    assert Decimal(result["total_amount"]) == Decimal("12.50")
    assert result["currency"] == "USD"
    assert result["estimated"] is False
    assert len(result["periods"]) == 1


def test_aggregate_services():
    result = aggregate_services(sample_response())

    assert result[0]["service"] == "Amazon EC2"
    assert result[0]["amount"] == "10.00"
    assert result[1]["service"] == "Amazon S3"
    assert result[1]["amount"] == "2.50"


def test_empty_response():
    result = normalize_cost_response({"ResultsByTime": []})

    assert result["total_amount"] == "0"
    assert result["periods"] == []
