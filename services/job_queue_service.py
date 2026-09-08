"""Async job queue service using Redis-Celery."""
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Any

from celery.result import AsyncResult
from db.database import get_db
from db.models.report import Report


logger = logging.getLogger(__name__)


class JobQueueService:
    """Service for managing async job queue operations."""

    @staticmethod
    async def enqueue_job(
        *, file_name: str, callback_url: str, received_at: datetime
    ) -> str:
        """
        Create and enqueue a report processing job.

        Returns:
            str: The generated job_id
        """
        job_id = str(uuid4())
        file_type = Path(file_name).suffix.lower().lstrip(".")

        async with get_db() as session:
            report = Report(
                id=job_id,
                job_id=job_id,
                file_name=file_name,
                file_type=file_type,
                callback_url=callback_url,
                status="pending",
                created_at=received_at,
            )
            session.add(report)
            await session.commit()

        logger.info("Job %s queued for processing. filename=%s type=%s callback_url=%s", job_id, file_name, file_type, callback_url)

        # Trigger Celery task with file upload
        from tasks import process_report_task

        process_report_task.delay(
            job_id=job_id,
            file_name=file_name,
            callback_url=callback_url,
            received_at=received_at.isoformat(),
        )

        return job_id

    @staticmethod
    async def get_job_status(job_id: str) -> Report | None:
        """Retrieve the current status of a processing job."""
        async with get_db() as session:
            return await session.get(Report, job_id)

    @classmethod
    async def update_processing(cls, job_id: str):
        """Mark job as being processed."""
        async with get_db() as session:
            report: Report | None = await session.get(Report, job_id)
            if report:
                report.status = "processing"
                report.started_processing_at = datetime.now(timezone.utc)
                session.add(report)
                await session.commit()
                logger.info("Job %s now processing", job_id)

    @classmethod
    async def complete_job(cls, job_id: str):
        """Mark job as completed."""
        async with get_db() as session:
            report: Report | None = await session.get(Report, job_id)
            if report:
                report.status = "completed"
                report.completed_at = datetime.now(timezone.utc)
                session.add(report)
                await session.commit()
                logger.info("Job %s completed successfully", job_id)

    @classmethod
    async def fail_job(cls, job_id: str, error_message: str | None = None):
        """Mark job as failed and record error."""
        async with get_db() as session:
            report: Report | None = await session.get(Report, job_id)
            if report:
                report.status = "failed"
                report.completed_at = datetime.now(timezone.utc)
                report.error_message = error_message
                session.add(report)
                await session.commit()
                logger.info("Job %s failed with error: %s", job_id, error_message)
