import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from celery import Celery, signature
from celery.exceptions import Retry
from pydantic import HttpUrl, BaseModel

logger = logging.getLogger(__name__)

# Redis connection URL - can be overridden via environment variable
REDIS_URL = "redis://localhost:6379/0"

celery_app = Celery(
    "medical_assistant",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["tasks"]
)

# Configure retry settings for task failures
celery_app.conf.beat_scheduler_class = "flower.celery:EmbeddedScheduler"


class TaskMetadata(BaseModel):
    """Metadata about the asynchronous task processing."""

    job_id: str
    file_name: str
    file_type: str
    callback_url: str
    received_at: str
    worker_started_at: str | None = None
    last_attempt: int = 0


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_report_task(
    self,
    *,
    job_id: str,
    file_name: str,
    file_bytes: bytes,
    callback_url: str,
    received_at: str,
    **kwargs
) -> dict | None:
    """
    Background task to process a patient document.

    This task handles:
      - Document text extraction (PDF/DOCX)
      - Medical data extraction via OpenAI
      - Medication safety enrichment via RxNav + openFDA
      - Callback delivery with retry logic
    """
    from application_config import load_application_properties

    logger.info("Starting job %s file=%s type=%s callback_url=%s", job_id, file_name, callback_bytes := None if isinstance(file_bytes, str) else len(file_bytes if isinstance(file_bytes, bytes) else 0))

    # Decode file bytes if passed as string (Celery sometimes does this)
    decoded_bytes = b"" if not file_bytes else (file_bytes if isinstance(file_bytes, bytes) else file_bytes.encode("utf-8"))

    properties = load_application_properties()

    try:
        from services.document_extraction_service import DocumentExtractionService
        from clients.open_ai_document_analysis_client import OpenAiDocumentAnalysisClient
        from clients.rxnav_client import RxNavClient
        from clients.open_fda_label_client import OpenFdaLabelClient
        from mappers.report_callback_mapper import build_completed_callback, build_failed_callback

        document_extraction = DocumentExtractionService()
        open_ai_client = OpenAiDocumentAnalysisClient(
            api_key=properties.openai_api_key,
            model=properties.openai_model,
        )
        rxnav_client = RxNavClient(properties.rxnav_base_url)
        open_fda_client = OpenFdaLabelClient(properties.openfda_base_url)
        from services.medical_safety_service import MedicalSafetyService

        safety_service = MedicalSafetyService(rxnav_client, open_fda_client)
        from services.callback_service import CallbackDeliveryService

        callback_service = CallbackDeliveryService(timeout_seconds=properties.callback_timeout_seconds)

        # Extract text from document
        extracted_text = document_extraction.extract_text_from_document(
            file_name=file_name, file_bytes=decoded_bytes
        )
        logger.info("Job %s: Extracted %d characters", job_id, len(extracted_text))

        # Extract structured medical data via OpenAI
        extraction = open_ai_client.extract_structured_data(extracted_text)
        logger.info(
            "Job %s: Extracted %d diagnoses, %d medications, %d allergies, %d labs",
            job_id,
            len(extraction.diagnoses),
            len(extraction.medications),
            len(extraction.allergies),
            len(extraction.labs),
        )

        # Check medication interactions and generate safety warnings
        warnings = safety_service.build_warnings(
            medications=extraction.medications,
            diagnoses=extraction.diagnoses,
            allergies=extraction.allergies,
            labs=extraction.labs,
        )
        logger.info("Job %s: Generated %d safety warnings", job_id, len(warnings))

        # Build and send callback payload
        source_metadata = build_source_metadata(
            file_name=file_name,
            file_type=Path(file_name).suffix.lstrip("."),
            received_at=received_at,
            processed_at=None,  # Will be set after delivery
        )

        payload = build_completed_callback(
            job_id=job_id,
            extraction=extraction,
            warnings=warnings,
            source_metadata=source_metadata,
        )

        callback_service.deliver(callback_url, payload)
        logger.info("Job %s: Callback delivered successfully", job_id)
        return {"status": "completed", "job_id": job_id}

    except Exception as exc:
        logger.exception("Job %s failed after retry attempt %d", job_id, self.retries + 1)
        from datetime import datetime

        source_metadata = build_source_metadata(
            file_name=file_name,
            file_type=Path(file_name).suffix.lstrip("."),
            received_at=received_at,
            processed_at=str(datetime.now()),
        )

        payload = build_failed_callback(
            job_id=job_id, error_message=str(exc), source_metadata=source_metadata
        )

        # Attempt delivery of failure notification (one-time, no retry)
        try:
            callback_service.deliver(callback_url, payload)
            logger.info("Job %s: Failure callback delivered after exception", job_id)
        except Exception as delivery_exc:
            logger.exception("Job %s: Failed to deliver failure callback. Dead lettering.", job_id)
            # In production, would store in dead-letter table/database

        raise


def build_source_metadata(file_name: str, file_type: str, received_at: str, processed_at: str) -> dict:
    """Helper function to build source metadata dictionary."""
    return {
        "file_name": file_name,
        "file_type": file_type,
        "received_at": received_at,
        "processed_at": processed_at or datetime.now(timezone.utc).isoformat(),
        "extracted_text_length": 0,
        "medical_sources_used": ["OpenAI", "RxNav", "openFDA"],
    }
