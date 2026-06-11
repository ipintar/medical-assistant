import json
from urllib.request import Request, urlopen


# Service that delivers asynchronous processing results to an external callback URL.
class CallbackDeliveryService:
    def __init__(self, timeout_seconds: int) -> None:
        self._timeout_seconds = timeout_seconds

    def deliver(self, callback_url: str, payload: dict) -> None:
        request = Request(
            url=callback_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urlopen(request, timeout=self._timeout_seconds) as response:
            response.read()
