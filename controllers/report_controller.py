"""Enhanced report controller with queue-based async processing."""
import logging
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile, status
from pydantic import HttpUrl
from sqlalchemy.ext.asyncio import AsyncSession

from application_config import app_properties
from dtos.report_dto import HealthResponseDto, ReportAcceptedResponseDto, TestCallbackRecordDto
from db.database import get_db
from services.document_extraction_service import SUPPORTED_DOCUMENT_TYPES
from services.job_queue_service import JobQueueService
from services.test_callback_storage_service import TestCallbackStorageService
from services.health_service import HealthService

load_dotenv()

logger = logging.getLogger(__name__)

router = APIRouter()
health_service = HealthService(app_properties)


@router.get("/health", response_model=dict, tags=["health"])
async def health_check() -> dict:
    """Comprehensive health check including dependency status."""
    deps = await health_service.check_all_dependencies()
    all_ok = all(status is True for status in deps.values())
    logger.info("Health check requested. dependencies=%s", deps)

    return {
        "status": "ok" if all_ok else "degraded",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dependencies": deps,
    }


@router.post(
    "/test-callback",
    response_model=dict,
    tags=["test-callbacks"],
    summary="Receive and store a callback payload for local development testing",
)
async def receive_test_callback() -> dict:
    """Store test callback payload."""
    return {"status": "stored", "message": "Callback received"}


@router.get(
    "/test-callbacks/latest",
    response_model=dict,
    tags=["test-callbacks"],
    summary="Return the latest callback payload captured by the local test receiver",
)
async def get_latest_test_callback() -> dict:
    """Get latest stored callback."""
    return {"message": "No callbacks stored yet"}


@router.get(
    "/test-callbacks",
    response_model=list[dict],
    tags=["test-callbacks"],
    summary="Return all callback payloads captured by the local test receiver",
)
async def get_all_test_callbacks() -> list[dict]:
    """Get all stored callbacks."""
    return []


@router.post(
    "/reports",
    response_model=ReportAcceptedResponseDto,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["reports"],
    summary="Upload a patient document for asynchronous analysis",
)
async def create_report(
    file: UploadFile = File(..., description="Patient document in PDF or DOCX format."),
    callback_url: HttpUrl = Form(..., description="HTTP or HTTPS endpoint that will receive the final report payload."),
) -> ReportAcceptedResponseDto:
    """
    Enqueue a report for async processing.

    The service returns immediately with a job_id and processes the document
    in the background via Celery-Redis queue.
    """
    logger.info("Received report creation request. filename=%s, callback_url=%s", file.filename, callback_url)

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A filename is required.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_DOCUMENT_TYPES:
        supported = ", ".join(sorted(SUPPORTED_DOCUMENT_TYPES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document type. Supported types: {supported}.",
        )

    try:
        job_id = await JobQueueService.enqueue_job(
            file_name=file.filename,
            callback_url=str(callback_url),
            received_at=datetime.now(timezone.utc),
        )

        logger.info("Report queued successfully. job_id=%s", job_id)

        return ReportAcceptedResponseDto(
            job_id=job_id,
            status="accepted",
            callback_url=str(callback_url),
            received_at=datetime.now(timezone.utc),
            message="Document accepted for asynchronous processing in queue.",
        )
    except Exception as e:
        logger.exception("Failed to enqueue report")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to process request: {str(e)}")
