# Medical Assistant Service

Medical Assistant Service is an **async REST microservice with Celery-Redis** for processing patient documents and returning structured clinical output through a callback endpoint.

## Architecture (v0.2)

### Key Features in This Upgrade:
- **Async Job Queue**: Celery with Redis broker for reliable background processing
- **Persistent State**: PostgreSQL database tracks all processing jobs
- **Retry Logic**: Automatic retries for failed callbacks via Celery
- **Dependency Health Checks**: Real-time monitoring of OpenAI, RxNav, and openFDA
- **Docker Support**: Production-ready containerization with Compose

## Current Scope (v0.2)

- Upload a patient document in `PDF` or `DOCX` format.
- Extract structured medical content with OpenAI.
- Enrich medication safety findings with `RxNav` normalization and `openFDA`
  drug labeling data.
- Deliver the final report to a caller-provided callback URL **with retry logic**.
- Expose interactive Swagger documentation through FastAPI.
- Track all processing jobs in PostgreSQL for auditability.

## Architecture

The project uses a layered architecture with Celery-Redis for background job processing:

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│   Client    │────▶│  FastAPI     │────▶│  Redis Queue │
│             │     │  Controller  │     │              │
└─────────────┘     └──────────────┘     └───────┬──────┘
                                                 │
                                                  ▼
                                          ┌──────────────┐
                                          │   Celery     │
                                          │   Worker     │
                                          └───────┬──────┘
                                                  │
        ┌─────────────────────────────────────────┼─────────────────────────────────────────┐
        ▼                                         ▼                                         ▼
  ┌─────────────┐                       ┌─────────────┐                       ┌─────────────┐
  │   OpenAI    │                       │   RxNav     │                       │   openFDA   │
  │ API         │                       │ (NLM)       │                       │ API         │
  └─────────────┘                       └─────────────┘                       └─────────────┘
```

**Layer Breakdown:**
- `controllers/`: HTTP request handling, validation, and response formatting
- `dtos/`: Pydantic models for requests and responses (request/response contracts)
- `mappers/`: Assembling complex payloads for callbacks and error reporting
- `services/
  - orchestration: Business logic separation
  - job queue: Async job management (Celery integration)
  - document extraction: PDF/DOCX text extraction
  - callback service: HTTP delivery with error handling
- `clients/`: External API integrations (OpenAI, RxNav, openFDA, Redis)
- `db/
  - models: SQLAlchemy ORM models for job tracking
  - database: Async session management and connection pooling

## API flow

1. `POST /reports` receives a multipart form request with:
   - `file`: patient document (`.pdf` or `.docx`)
   - `callback_url`: URL that will receive the final JSON payload
2. The API returns `202 Accepted` with a generated `job_id`.
3. The service processes the document in the background.
4. When processing completes, the service sends a JSON payload to the callback:
   - `report.completed`
   - or `report.failed`

## Local callback testing

For development, the service also exposes a simple in-memory callback receiver:

- `POST /test-callback`
- `GET /test-callbacks/latest`
- `GET /test-callbacks`

Recommended local test flow:

1. Start the app locally, for example on `http://127.0.0.1:8001`.
2. Send `POST /reports`.
3. Set `callback_url` to `http://127.0.0.1:8001/test-callback`.
4. After processing finishes, open `GET /test-callbacks/latest`.
5. Inspect the stored callback JSON in Swagger or the browser.

Notes:

- The local test callback store is in-memory only.
- Stored callback payloads are lost when the app restarts.

## Callback payload shape

Successful callbacks contain:

- `event`
- `report.job_id`
- `report.source_metadata`
- `report.patient_summary`
- `report.diagnoses`
- `report.medications`
- `report.allergies`
- `report.labs`
- `report.interaction_warnings`
- `report.clinical_notes`

Failure callbacks contain:

- `event`
- `job_id`
- `status`
- `generated_at`
- `source_metadata`
- `error_message`

## Run locally (Docker Compose)

### Prerequisites
- Docker and Docker Compose installed
- Access to OpenAI API key

### Quick Start
```bash
# 1. Copy environment variables from example
cp .env.example .env
# Edit .env with your actual credentials

# 2. Start all services (Redis, Web app, Celery worker)
docker-compose up -d

# 3. Check status
docker-compose ps

# 4. Access the API
curl http://localhost:8000/health
```

### Running Individual Services
```bash
# Start web server only (for Swagger UI)
docker-compose up web

# Start Celery worker for background processing
docker-compose up worker

# Monitor with Flower (visual task dashboard)
docker-compose up flower
```

### Local Development (without Docker)
```bash
# Activate virtual environment
source .venv/bin/activate  # or venv/bin/activate on Windows

# Install dependencies
pip install -r requirements.txt

# Start Redis (separate terminal)
sudo redis-server --daemonize yes

# Start PostgreSQL (separate terminal) or use Docker
sudo systemctl start postgresql

# Configure environment variables
cp .env.example .env
# Edit .env with your actual credentials

# Initialize database tables (using Alembic in production)
alembic upgrade head

# Start the web server
uvicorn app:app --reload

# In another terminal, start Celery worker
celery -A tasks worker --loglevel=info
```

Swagger UI will be available at:
- `http://127.0.0.1:8000/docs` (interactive documentation)
- `http://127.0.0.1:8000/redoc` (static version)

Celery Flower dashboard (for monitoring tasks):
- `http://localhost:5555`

## API flow

```bash
curl -X POST "http://127.0.0.1:8000/reports" \
  -F "file=@patient-record.pdf" \
  -F "callback_url=https://example.com/api/report-callback"
```

## Example success callback

```json
{
  "event": "report.completed",
  "report": {
    "job_id": "d8ea1b0a-b740-449c-afdc-5a2364f44ce8",
    "status": "completed",
    "generated_at": "2026-05-26T12:00:00Z",
    "source_metadata": {
      "file_name": "patient-record.pdf",
      "file_type": "pdf",
      "received_at": "2026-05-26T11:59:40Z",
      "processed_at": "2026-05-26T12:00:00Z",
      "extracted_text_length": 8421,
      "medical_sources_used": ["OpenAI", "RxNav", "openFDA"]
    },
    "patient_summary": "Patient with hypertension and chronic kidney disease on chronic therapy.",
    "diagnoses": ["Hypertension", "Chronic kidney disease"],
    "medications": [
      {
        "name": "warfarin",
        "dose": "5 mg",
        "frequency": "once daily",
        "source_text": "Warfarin 5 mg once daily"
      },
      {
        "name": "ibuprofen",
        "dose": "400 mg",
        "frequency": "as needed",
        "source_text": "Ibuprofen 400 mg as needed"
      }
    ],
    "allergies": ["Penicillin"],
    "labs": [
      {
        "name": "Creatinine",
        "value": "156",
        "unit": "umol/L",
        "reference_range": "64-104",
        "interpretation": "high"
      }
    ],
    "interaction_warnings": [
      {
        "severity": "medium",
        "title": "Warfarin 5 mg once daily and Ibuprofen 400 mg as needed",
        "message": "Potential safety correlation detected between 'Warfarin 5 mg once daily' and 'Ibuprofen 400 mg as needed' in the drug interactions section.",
        "action": "Review the official prescribing information and confirm whether the interaction is clinically relevant for this patient.",
        "medications": ["Warfarin 5 mg once daily", "Ibuprofen 400 mg as needed"],
        "evidence": "example evidence snippet",
        "source": "openFDA label + RxNav normalization"
      }
    ],
    "clinical_notes": ["Consider review of renal function and bleeding risk."]
  }
}
```

## Notes about the medical enrichment MVP

- `RxNav` is used to normalize medication names to RxCUI identifiers.
- `openFDA` drug labels are used as an evidence source for contraindication and
  interaction text.
- The current correlation logic uses structured extraction plus text matching in
  official label sections. It is a practical MVP, not a complete clinical
  rules engine.
- A later phase should add persistent jobs, retry handling, OCR, queueing,
  observability, and stronger clinical knowledge sources.
