"""Health check service with dependency status monitoring."""
import logging
from urllib.parse import urlparse

import httpx
import redis.asyncio as aioredis


logger = logging.getLogger(__name__)


class HealthService:
    """Monitors service health and external dependencies."""

    def __init__(self, properties):
        self.properties = properties
        self._redis_client = None

    async def _get_redis_client(self) -> aioredis.Redis:
        """Lazily initialize Redis client."""
        if not self._redis_client:
            self._redis_client = aioredis.from_url(
                self.properties.redis_url, encoding="utf-8", decode_responses=True
            )
        return self._redis_client

    async def check_all_dependencies(self) -> dict[str, bool | str]:
        """Check health status of all external dependencies."""
        results = {}

        # Check Redis
        try:
            redis_client = await self._get_redis_client()
            await redis_client.ping()
            results["redis"] = True
        except Exception as e:
            logger.error("Redis connection failed: %r", e)
            results["redis"] = str(e)

        # Check OpenAI
        try:
            headers = {"Authorization": f"Bearer {self.properties.openai_api_key}"}
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    "https://api.openai.com/v1/health", headers=headers, timeout=3.0
                )
                if response.status_code == 200:
                    results["openai"] = True
                else:
                    results["openai"] = f"Status {response.status_code}"
        except Exception as e:
            logger.error("OpenAI health check failed: %r", e)
            results["openai"] = str(e)

        # Check RxNav
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                response = await client.get(
                    f"{self.properties.rxnav_base_url}/status/", timeout=3.0
                )
                if response.status_code == 200:
                    results["rxnav"] = True
                else:
                    results["rxnav"] = f"Status {response.status_code}"
        except Exception as e:
            logger.error("RxNav health check failed: %r", e)
            results["rxnav"] = str(e)

        # Check openFDA
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                response = await client.get(
                    f"{self.properties.openfda_base_url}/drug/label/", timeout=3.0
                )
                if response.status_code in (200, 400):
                    results["openFDA"] = True or isinstance(e, httpx.ConnectError)
                else:
                    results["openFDA"] = f"Status {response.status_code}"
        except Exception as e:
            logger.error("openFDA health check failed: %r", e)
            results["openFDA"] = str(e)

        return results

    async def get_health_status(self) -> dict:
        """Get comprehensive health status."""
        deps = await self.check_all_dependencies()
        all_ok = all(status is True for status in deps.values())

        return {
            "status": "ok" if all_ok else "degraded",
            "timestamp": None,  # Will be set by controller
            "dependencies": deps,
            "service_version": "0.2.0",
            "environment": os.getenv("ENVIRONMENT", "development"),
        }
