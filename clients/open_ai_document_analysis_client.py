import json

from openai import OpenAI

from dtos.report_dto import DocumentExtractionDto
from prompts import EXTRACTION_PROMPT


# Client responsible for turning raw document text into structured medical JSON.
class OpenAiDocumentAnalysisClient:
    def __init__(self, api_key: str, model: str) -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model

    def extract_structured_data(self, document_text: str) -> DocumentExtractionDto:
        if not document_text.strip():
            return DocumentExtractionDto()

        completion = self._create_completion(document_text[:15000])
        message = completion.choices[0].message.content or "{}"
        payload = json.loads(_strip_json_fences(message))
        return DocumentExtractionDto.model_validate(payload)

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
