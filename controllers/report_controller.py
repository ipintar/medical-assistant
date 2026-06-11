import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, BackgroundTasks, Body, File, Form, HTTPException, UploadFile, status
from pydantic import HttpUrl

from application_config import load_application_properties
from dtos.report_dto import (
    HealthResponseDto,
    ReportAcceptedResponseDto,
    TestCallbackReceivedResponseDto,
    TestCallbackRecordDto,
)
from services.document_extraction_service import SUPPORTED_DOCUMENT_TYPES
from services.report_orchestration_service import ReportOrchestrationService
from services.test_callback_storage_service import TestCallbackStorageService


load_dotenv()

logger = logging.getLogger(__name__)

router = APIRouter()
application_properties = load_application_properties()
report_orchestration_service = ReportOrchestrationService.from_application_properties(application_properties)
test_callback_storage_service = TestCallbackStorageService()


@router.get("/health", response_model=HealthResponseDto, tags=["health"])
async def health_check() -> HealthResponseDto:
    logger.info("Health check requested.")
    return HealthResponseDto(status="ok")


@router.post(
    "/test-callback",
    response_model=TestCallbackReceivedResponseDto,
    tags=["test-callbacks"],
    summary="Receive and store a callback payload for local development testing",
)
async def receive_test_callback(
    payload: dict = Body(..., description="Any JSON payload sent by the report callback flow."),
) -> TestCallbackReceivedResponseDto:
    test_callback_storage_service.save_callback(payload)
    logger.info(
        "Stored test callback payload. total_callbacks=%s payload_keys=%s",
        test_callback_storage_service.get_total_callbacks(),
        sorted(payload.keys()),
    )
    return TestCallbackReceivedResponseDto(
        status="stored",
        total_callbacks=test_callback_storage_service.get_total_callbacks(),
    )


@router.get(
    "/test-callbacks/latest",
    response_model=TestCallbackRecordDto,
    tags=["test-callbacks"],
    summary="Return the latest callback payload captured by the local test receiver",
)
async def get_latest_test_callback() -> TestCallbackRecordDto:
    latest_callback = test_callback_storage_service.get_latest_callback()
    if latest_callback is None:
        logger.info("Latest test callback requested, but no callbacks have been stored yet.")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No callback payloads have been received yet.")
    logger.info("Latest test callback requested and returned successfully.")
    return latest_callback


@router.get(
    "/test-callbacks",
    response_model=list[TestCallbackRecordDto],
    tags=["test-callbacks"],
    summary="Return all callback payloads captured by the local test receiver",
)
async def get_all_test_callbacks() -> list[TestCallbackRecordDto]:
    logger.info(
        "All test callbacks requested. total_callbacks=%s",
        test_callback_storage_service.get_total_callbacks(),
    )
    return test_callback_storage_service.get_all_callbacks()


@router.post(
    "/reports",
    response_model=ReportAcceptedResponseDto,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["reports"],
    summary="Upload a patient document for asynchronous analysis",
)
async def create_report(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Patient document in PDF or DOCX format."),
    callback_url: HttpUrl = Form(..., description="HTTP or HTTPS endpoint that will receive the final report payload."),
) -> ReportAcceptedResponseDto:
    logger.info(
        "Received report creation request. filename=%s callback_url=%s",
        file.filename,
        callback_url,
    )

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A filename is required.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_DOCUMENT_TYPES:
        supported = ", ".join(sorted(SUPPORTED_DOCUMENT_TYPES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document type. Supported types: {supported}.",
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is empty.")

    job_id = str(uuid4())
    received_at = datetime.now(timezone.utc)
    logger.info(
        "Accepted report job. job_id=%s filename=%s file_type=%s file_size_bytes=%s",
        job_id,
        file.filename,
        suffix,
        len(file_bytes),
    )

    background_tasks.add_task(
        report_orchestration_service.process_and_deliver,
        job_id=job_id,
        file_name=file.filename,
        file_bytes=file_bytes,
        callback_url=str(callback_url),
        received_at=received_at,
    )
    logger.info("Scheduled background processing. job_id=%s callback_url=%s", job_id, callback_url)

    return ReportAcceptedResponseDto(
        job_id=job_id,
        status="accepted",
        callback_url=str(callback_url),
        received_at=received_at,
        message="Document accepted for asynchronous processing.",
    )
