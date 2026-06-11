# Medical Assistant Service

Medical Assistant Service is an asynchronous REST microservice for processing
patient documents and returning structured clinical output through a callback
endpoint.

## Current MVP scope

- Upload a patient document in `PDF` or `DOCX` format.
- Extract structured medical content with OpenAI.
- Enrich medication safety findings with `RxNav` normalization and `openFDA`
  drug labeling data.
- Deliver the final report to a caller-provided callback URL.
- Expose interactive Swagger documentation through FastAPI.

## Architecture

The project is intentionally split into small layers so that future work can
grow without rewriting the service:

- `controllers/`: HTTP endpoints and request handling.
- `dtos/`: Pydantic models for requests, responses, and callback payloads.
- `mappers/`: payload assembly for completed and failed callbacks.
- `services/`: orchestration, callback delivery, and medical safety logic.
- `clients/`: external provider integrations such as OpenAI, RxNav, and openFDA.
- `services/document_extraction_service.py`: document parsing for supported file types.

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

## Run locally

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the service:

```bash
uvicorn app:app --reload
```

Swagger UI will be available at:

- `http://127.0.0.1:8000/docs`
- `http://127.0.0.1:8000/redoc`

## Example request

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
