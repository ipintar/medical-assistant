from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from pydantic import HttpUrl

from application_config import load_application_properties
from dtos.report_dto import HealthResponseDto, ReportAcceptedResponseDto
from services.document_extraction_service import SUPPORTED_DOCUMENT_TYPES
from services.report_orchestration_service import ReportOrchestrationService


load_dotenv()

router = APIRouter()
application_properties = load_application_properties()
report_orchestration_service = ReportOrchestrationService.from_application_properties(application_properties)


@router.get("/health", response_model=HealthResponseDto, tags=["health"])
async def health_check() -> HealthResponseDto:
    return HealthResponseDto(status="ok")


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

    background_tasks.add_task(
        report_orchestration_service.process_and_deliver,
        job_id=job_id,
        file_name=file.filename,
        file_bytes=file_bytes,
        callback_url=str(callback_url),
        received_at=received_at,
    )

    return ReportAcceptedResponseDto(
        job_id=job_id,
        status="accepted",
        callback_url=str(callback_url),
        received_at=received_at,
        message="Document accepted for asynchronous processing.",
    )
