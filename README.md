## Local development

### Requirements

- Docker Desktop
- uv
- Python 3.12
- AWS CLI configured with read-only Cost Explorer access for live ingestion

### Start PostgreSQL

```bash
make db-up
docker compose ps
```

### Apply migrations

```bash
make migrate
```

### Start the API

```bash
make api
```

### API endpoints

| Method | Endpoint                  | Purpose                             |
| ------ | ------------------------- | ----------------------------------- |
| GET    | `/health`                 | API process health                  |
| GET    | `/ready`                  | Database connectivity               |
| GET    | `/api/v1/costs/summary`   | Stored daily or monthly costs       |
| GET    | `/api/v1/costs/services`  | Stored service breakdown            |
| POST   | `/api/v1/ingestion/costs` | Import costs from AWS Cost Explorer |

### Ingest AWS costs

```bash
curl -fsS -X POST \
  "http://127.0.0.1:8000/api/v1/ingestion/costs?start_date=2026-11-01&end_date=2026-12-01"
```

### Query stored costs

```bash
curl -fsS \
  "http://127.0.0.1:8000/api/v1/costs/summary?start_date=2026-11-01&end_date=2026-12-01&granularity=MONTHLY"
```

```bash
curl -fsS \
  "http://127.0.0.1:8000/api/v1/costs/services?start_date=2026-11-01&end_date=2026-12-01"
```

### Tests and lint

```bash
make lint
make test
```

### Stop PostgreSQL

```bash
make db-down
```

Stopping the container preserves its named volume and stored database data.

## Phase 3 — Cost Intelligence and Analytics

CloudSage analytics operate on persisted AWS Cost Explorer data. Analytics
requests do not call AWS APIs.

### Analytics endpoints

All endpoints are under `/api/v1/analytics`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/trends` | Daily or monthly cost trends |
| GET | `/comparison` | Compare equal-length periods |
| GET | `/services` | Service contribution and top-three concentration |
| GET | `/growth` | Service-level spending changes |
| GET | `/anomalies` | Deterministic daily-spend anomaly detection |
| GET | `/budgets` | Monthly budget utilization |
| PUT | `/budgets` | Create or update a monthly budget |

### Example requests

```bash
curl -fsS \
  "http://127.0.0.1:8000/api/v1/analytics/trends?start_date=2026-11-01&end_date=2026-12-01&granularity=MONTHLY"

curl -fsS \
  "http://127.0.0.1:8000/api/v1/analytics/comparison?start_date=2026-11-01&end_date=2026-12-01"

curl -fsS \
  "http://127.0.0.1:8000/api/v1/analytics/services?start_date=2026-11-01&end_date=2026-12-01"

curl -fsS \
  "http://127.0.0.1:8000/api/v1/analytics/growth?start_date=2026-11-01&end_date=2026-12-01"

curl -fsS \
  "http://127.0.0.1:8000/api/v1/analytics/anomalies?start_date=2026-11-01&end_date=2026-12-01"
