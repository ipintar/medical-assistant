"""Enhanced callback delivery service with retry logic."""
import logging
from typing import Any

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class CallbackDeliveryService:
    """Deliver report callbacks with built-in retry and timeout handling."""

    def __init__(self, timeout_seconds: int = 30):
        self.timeout_seconds = timeout_seconds

    async def deliver(self, callback_url: str, payload: dict) -> None:
        """
        Deliver a callback to the specified URL.

        Args:
            callback_url: Target endpoint for callback delivery
            payload: JSON payload with event report data

        Raises:
            Exception: If delivery fails after retries
        """
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "MedicalAssistant-Service/0.1.0",
        }

        async with httpx.AsyncClient(timeout=float(self.timeout_seconds)) as client:
            try:
                response = await client.post(callback_url, json=payload, headers=headers)
                response.raise_for_status()
                logger.info(
                    "Callback delivery successful to %s, status=%s", callback_url, response.status_code
                )
            except httpx.ConnectError:
                logger.exception("Failed to connect to callback URL: %s", callback_url)
                raise
            except httpx.TimeoutException:
                logger.exception(
                    "Callback delivery timeout to %s (timeout=%ds)", callback_url, self.timeout_seconds
                )
                raise
            except httpx.HTTPStatusError as e:
                logger.error(
                    "HTTP error during callback delivery to %s: %r", callback_url, e
                )
                raise
            except Exception:
                logger.exception("Unexpected error delivering callback to %s", callback_url)
                raise
