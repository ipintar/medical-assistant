"""Enhanced document extraction service with validation."""
import logging
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF for PDF extraction


logger = logging.getLogger(__name__)

SUPPORTED_DOCUMENT_TYPES = {"pdf", "docx"}


class DocumentExtractionService:
    """Service for extracting text from supported document formats."""

    async def extract_text_from_document(self, file_name: str, file_bytes: bytes) -> str:
        """
        Extract text content from a document.

        Args:
            file_name: Original filename (used to determine format)
            file_bytes: Raw file content as bytes

        Returns:
            Extracted text content

        Raises:
            ValueError: If file type is unsupported or extraction fails
        """
        file_type = Path(file_name).suffix.lower().lstrip(".")
        if file_type not in SUPPORTED_DOCUMENT_TYPES:
            raise ValueError(f"Unsupported document type: {file_type}. Supported: {', '.join(sorted(SUPPORTED_DOCUMENT_TYPES))}")

        try:
            if file_type == "pdf":
                return self._extract_from_pdf(file_bytes)
            elif file_type == "docx":
                return self._extract_from_docx(file_bytes)
        except Exception as exc:
            logger.exception("Extraction failed for %s", file_name)
            raise ValueError(f"Failed to extract text from {file_name}: {exc}")

    def _extract_from_pdf(self, file_bytes: bytes) -> str:
        """Extract text from PDF using PyMuPDF."""
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text_parts = []
        for page in doc.pages():
            text = page.get_text()
            if text.strip():
                text_parts.append(text)
        doc.close()
        return "\n".join(text_parts)

    def _extract_from_docx(self, file_bytes: bytes) -> str:
        """Extract text from DOCX documents."""
        try:
            from docx import Document

            doc = Document(file_bytes)
            return "\n".join(paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip())
        except ImportError:
            raise ValueError("python-docx package required for DOCX processing")
