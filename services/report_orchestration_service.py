import logging
from datetime import datetime, timezone
from pathlib import Path

from application_config import ApplicationProperties
from clients.open_ai_document_analysis_client import OpenAiDocumentAnalysisClient
from clients.open_fda_label_client import OpenFdaLabelClient
from clients.rxnav_client import RxNavClient
from dtos.report_dto import SourceMetadataDto
from mappers.report_callback_mapper import build_completed_callback, build_failed_callback
from services.callback_service import CallbackDeliveryService
from services.document_extraction_service import DocumentExtractionService
from services.medical_safety_service import MedicalSafetyService


logger = logging.getLogger(__name__)


# Main orchestration service for extraction, enrichment, and callback delivery.
class ReportOrchestrationService:
    def __init__(
        self,
        *,
        document_extraction_service: DocumentExtractionService,
        open_ai_document_analysis_client: OpenAiDocumentAnalysisClient,
        safety_service: MedicalSafetyService,
        callback_service: CallbackDeliveryService,
    ) -> None:
        self._document_extraction_service = document_extraction_service
        self._open_ai_document_analysis_client = open_ai_document_analysis_client
        self._safety_service = safety_service
        self._callback_service = callback_service

    @classmethod
    def from_application_properties(
        cls,
        application_properties: ApplicationProperties,
    ) -> "ReportOrchestrationService":
        document_extraction_service = DocumentExtractionService()
        open_ai_document_analysis_client = OpenAiDocumentAnalysisClient(
            api_key=application_properties.openai_api_key,
            model=application_properties.openai_model,
        )
        rxnav_client = RxNavClient(application_properties.rxnav_base_url)
        open_fda_label_client = OpenFdaLabelClient(application_properties.openfda_base_url)
        safety_service = MedicalSafetyService(rxnav_client, open_fda_label_client)
        callback_service = CallbackDeliveryService(application_properties.callback_timeout_seconds)
        return cls(
            document_extraction_service=document_extraction_service,
            open_ai_document_analysis_client=open_ai_document_analysis_client,
            safety_service=safety_service,
            callback_service=callback_service,
        )

    def process_and_deliver(
        self,
        *,
        job_id: str,
        file_name: str,
        file_bytes: bytes,
        callback_url: str,
        received_at: datetime,
    ) -> None:
        file_type = Path(file_name).suffix.lower().lstrip(".")
        logger.info(
            "Started report processing. job_id=%s filename=%s file_type=%s callback_url=%s",
            job_id,
            file_name,
            file_type,
            callback_url,
        )

        try:
            extracted_text = self._document_extraction_service.extract_text_from_document(file_name, file_bytes)
            logger.info(
                "Document text extracted successfully. job_id=%s extracted_text_length=%s",
                job_id,
                len(extracted_text),
            )
            extraction = self._open_ai_document_analysis_client.extract_structured_data(extracted_text)
            logger.info(
                "Structured extraction completed. job_id=%s diagnoses=%s medications=%s allergies=%s labs=%s",
                job_id,
                len(extraction.diagnoses),
                len(extraction.medications),
                len(extraction.allergies),
                len(extraction.labs),
            )
            warnings = self._safety_service.build_warnings(
                medications=extraction.medications,
                diagnoses=extraction.diagnoses,
                allergies=extraction.allergies,
                labs=extraction.labs,
            )
            logger.info(
                "Medical safety enrichment completed. job_id=%s warnings=%s",
                job_id,
                len(warnings),
            )
            source_metadata = SourceMetadataDto(
                file_name=file_name,
                file_type=file_type,
                received_at=received_at,
                processed_at=datetime.now(timezone.utc),
                extracted_text_length=len(extracted_text),
                medical_sources_used=["OpenAI", "RxNav", "openFDA"],
            )
            payload = build_completed_callback(
                job_id=job_id,
                extraction=extraction,
                warnings=warnings,
                source_metadata=source_metadata,
            )
            logger.info("Completed report payload assembly. job_id=%s event=report.completed", job_id)
        except Exception as exc:
            logger.exception("Failed to process job %s", job_id)
            source_metadata = SourceMetadataDto(
                file_name=file_name,
                file_type=file_type,
                received_at=received_at,
                processed_at=datetime.now(timezone.utc),
                extracted_text_length=0,
                medical_sources_used=["OpenAI", "RxNav", "openFDA"],
            )
            payload = build_failed_callback(
                job_id=job_id,
                error_message=str(exc),
                source_metadata=source_metadata,
            )
            logger.info("Built failure payload after processing error. job_id=%s event=report.failed", job_id)

        try:
            self._callback_service.deliver(callback_url, payload)
            logger.info("Finished callback delivery flow. job_id=%s", job_id)
        except Exception:
            logger.exception("Failed to deliver callback for job %s", job_id)
