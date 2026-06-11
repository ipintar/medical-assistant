from datetime import datetime, timezone

from dtos.report_dto import (
    CompletedReportCallbackDto,
    DocumentExtractionDto,
    FailedReportCallbackDto,
    InteractionWarningDto,
    ReportResultDto,
    SourceMetadataDto,
)


def build_completed_callback(
    *,
    job_id: str,
    extraction: DocumentExtractionDto,
    warnings: list[InteractionWarningDto],
    source_metadata: SourceMetadataDto,
) -> dict:
    report = ReportResultDto(
        job_id=job_id,
        status="completed",
        generated_at=datetime.now(timezone.utc),
        source_metadata=source_metadata,
        patient_summary=extraction.patient_summary,
        diagnoses=extraction.diagnoses,
        medications=extraction.medications,
        allergies=extraction.allergies,
        labs=extraction.labs,
        interaction_warnings=warnings,
        clinical_notes=extraction.clinical_notes,
    )

    callback = CompletedReportCallbackDto(
        event="report.completed",
        report=report,
    )
    return callback.model_dump(mode="json")


def build_failed_callback(
    *,
    job_id: str,
    error_message: str,
    source_metadata: SourceMetadataDto,
) -> dict:
    callback = FailedReportCallbackDto(
        event="report.failed",
        job_id=job_id,
        status="failed",
        generated_at=datetime.now(timezone.utc),
        source_metadata=source_metadata,
        error_message=error_message,
    )
    return callback.model_dump(mode="json")
