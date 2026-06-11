import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen


# Client for normalizing medication names to RxNorm identifiers through RxNav.
class RxNavClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    def resolve_rxcui(self, medication_name: str) -> str | None:
        params = urlencode(
            {
                "name": medication_name,
                "search": 2,
                "allsrc": 0,
            }
        )
        url = f"{self._base_url}/rxcui.json?{params}"

        try:
            with urlopen(url, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, ValueError):
            return None

        id_group = payload.get("idGroup") or {}
        rxcui_values = id_group.get("rxnormId") or []
        return rxcui_values[0] if rxcui_values else None
