from datetime import datetime
from typing import Any
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


# Simple response model used by infrastructure probes and monitoring.
class HealthResponseDto(BaseModel):
    status: Literal["ok"]


# Structured representation of a single lab result extracted from a document.
class LabResultDto(BaseModel):
    name: str
    value: str | None = None
    unit: str | None = None
    reference_range: str | None = None
    interpretation: str | None = None


# Core structured output produced by the extraction phase.
class DocumentExtractionDto(BaseModel):
    patient_summary: str | None = None
    diagnoses: list[str] = Field(default_factory=list)
    medications: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    labs: list[LabResultDto] = Field(default_factory=list)
    clinical_notes: list[str] = Field(default_factory=list)


# Normalized safety signal that can be returned in the final report.
class InteractionWarningDto(BaseModel):
    severity: Literal["high", "medium", "low", "unknown"] = "unknown"
    title: str
    message: str
    action: str
    medications: list[str] = Field(default_factory=list)
    evidence: str | None = None
    source: str


# Processing metadata that helps trace how and when a report was generated.
class SourceMetadataDto(BaseModel):
    file_name: str
    file_type: str
    received_at: datetime
    processed_at: datetime
    extracted_text_length: int = 0
    medical_sources_used: list[str] = Field(default_factory=list)


# Immediate API response returned when a document is accepted for background work.
class ReportAcceptedResponseDto(BaseModel):
    job_id: str
    status: Literal["accepted"]
    callback_url: HttpUrl
    received_at: datetime
    message: str


# Final structured report returned to the callback endpoint after processing.
class ReportResultDto(BaseModel):
    job_id: str
    status: Literal["completed"]
    generated_at: datetime
    source_metadata: SourceMetadataDto
    patient_summary: str | None = None
    diagnoses: list[str] = Field(default_factory=list)
    medications: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    labs: list[LabResultDto] = Field(default_factory=list)
    interaction_warnings: list[InteractionWarningDto] = Field(default_factory=list)
    clinical_notes: list[str] = Field(default_factory=list)


# Wrapper payload used when asynchronous processing finishes successfully.
class CompletedReportCallbackDto(BaseModel):
    event: Literal["report.completed"]
    report: ReportResultDto


# Wrapper payload used when asynchronous processing fails.
class FailedReportCallbackDto(BaseModel):
    event: Literal["report.failed"]
    job_id: str
    status: Literal["failed"]
    generated_at: datetime
    source_metadata: SourceMetadataDto
    error_message: str


# Lightweight record used by the local development callback receiver.
class TestCallbackRecordDto(BaseModel):
    received_at: datetime
    payload: dict[str, Any]


# Response returned after the local callback receiver stores a payload.
class TestCallbackReceivedResponseDto(BaseModel):
    status: Literal["stored"]
    total_callbacks: int
