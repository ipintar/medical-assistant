import json
import logging

from openai import OpenAI

from dtos.report_dto import DocumentExtractionDto
from prompts import EXTRACTION_PROMPT

logger = logging.getLogger(__name__)


# Client responsible for turning raw document text into structured medical JSON.
class OpenAiDocumentAnalysisClient:
    def __init__(self, api_key: str, model: str) -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model

    def extract_structured_data(self, document_text: str) -> DocumentExtractionDto:
        if not document_text.strip():
            logger.info("Skipping OpenAI extraction because the document text is empty.")
            return DocumentExtractionDto()

        logger.info(
            "Sending document text to OpenAI for structured extraction. input_length=%s truncated_length=%s model=%s",
            len(document_text),
            len(document_text[:15000]),
            self._model,
        )
        completion = self._create_completion(document_text[:15000])
        message = completion.choices[0].message.content or "{}"
        payload = json.loads(_strip_json_fences(message))
        extraction = DocumentExtractionDto.model_validate(payload)
        logger.info(
            "Received structured extraction from OpenAI. diagnoses=%s medications=%s allergies=%s labs=%s clinical_notes=%s",
            len(extraction.diagnoses),
            len(extraction.medications),
            len(extraction.allergies),
            len(extraction.labs),
            len(extraction.clinical_notes),
        )
        return extraction

    def _create_completion(self, document_text: str):
        return self._client.chat.completions.create(
            model=self._model,
            temperature=0,
            messages=[
                {"role": "system", "content": EXTRACTION_PROMPT},
                {"role": "user", "content": document_text},
            ],
        )


def _strip_json_fences(value: str) -> str:
    content = value.strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.startswith("json"):
            content = content[4:]
    return content.strip()
