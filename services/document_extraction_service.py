from io import BytesIO
import logging
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import fitz


SUPPORTED_DOCUMENT_TYPES = {".pdf", ".docx"}
WORD_NAMESPACE = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
logger = logging.getLogger(__name__)


class DocumentExtractionService:
    """Service responsible for extracting raw text from supported document types."""

    def extract_text_from_document(self, file_name: str, file_bytes: bytes) -> str:
        suffix = Path(file_name).suffix.lower()
        logger.info("Starting document text extraction. filename=%s file_type=%s", file_name, suffix)

        if suffix == ".pdf":
            return self._extract_text_from_pdf(file_bytes)
        if suffix == ".docx":
            return self._extract_text_from_docx(file_bytes)

        raise ValueError(f"Unsupported document type: {suffix or 'unknown'}")

    def _extract_text_from_pdf(self, file_bytes: bytes) -> str:
        document = fitz.open(stream=file_bytes, filetype="pdf")
        chunks: list[str] = []

        try:
            logger.info("Opened PDF document. total_pages=%s", document.page_count)
            for page_number, page in enumerate(document, start=1):
                page_text = page.get_text().strip()
                chunks.append(f"--- PAGE {page_number} ---")
                if page_text:
                    chunks.append(page_text)
        finally:
            document.close()

        extracted_text = "\n\n".join(chunks).strip()
        logger.info("Completed PDF text extraction. extracted_text_length=%s", len(extracted_text))
        return extracted_text

    def _extract_text_from_docx(self, file_bytes: bytes) -> str:
        with zipfile.ZipFile(BytesIO(file_bytes)) as archive:
            with archive.open("word/document.xml") as document_xml:
                root = ET.fromstring(document_xml.read())

        paragraphs: list[str] = []

        for paragraph in root.findall(".//w:p", WORD_NAMESPACE):
            text_parts = [
                node.text
                for node in paragraph.findall(".//w:t", WORD_NAMESPACE)
                if node.text
            ]
            if text_parts:
                paragraphs.append("".join(text_parts))

        extracted_text = "\n".join(paragraphs).strip()
        logger.info(
            "Completed DOCX text extraction. paragraph_count=%s extracted_text_length=%s",
            len(paragraphs),
            len(extracted_text),
        )
        return extracted_text
