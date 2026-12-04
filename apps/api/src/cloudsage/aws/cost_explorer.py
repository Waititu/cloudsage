from functools import lru_cache
from threading import Lock
from time import monotonic

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from cloudsage.config import get_settings


class CostExplorerClient:
    def __init__(self) -> None:
        settings = get_settings()

        session = boto3.Session(
            profile_name=settings.aws_profile or None,
            region_name=settings.aws_region,
        )

        self.client = session.client("ce", region_name=settings.aws_region)
        self.ttl = settings.cost_cache_ttl_seconds
        self._cache: dict[tuple, tuple[float, dict]] = {}
        self._lock = Lock()

    def get_cost_and_usage(
        self,
        start_date: str,
        end_date: str,
        granularity: str,
        group_by_service: bool = False,
    ) -> dict:
        key = (start_date, end_date, granularity, group_by_service)

        with self._lock:
            cached = self._cache.get(key)
            if cached and monotonic() - cached[0] < self.ttl:
                return cached[1]

        params = {
            "TimePeriod": {"Start": start_date, "End": end_date},
            "Granularity": granularity,
            "Metrics": ["UnblendedCost"],
        }

        if group_by_service:
            params["GroupBy"] = [{"Type": "DIMENSION", "Key": "SERVICE"}]

        results = []
        next_page_token = None

        try:
            while True:
                request = dict(params)
                if next_page_token:
                    request["NextPageToken"] = next_page_token

                response = self.client.get_cost_and_usage(**request)
                results.extend(response.get("ResultsByTime", []))
                next_page_token = response.get("NextPageToken")

                if not next_page_token:
                    break

        except (BotoCoreError, ClientError):
            raise

        result = {"ResultsByTime": results}

        with self._lock:
            self._cache[key] = (monotonic(), result)

        return result


@lru_cache
def get_cost_explorer_client() -> CostExplorerClient:
    return CostExplorerClient()
