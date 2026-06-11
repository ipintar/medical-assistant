import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen


# Client for reading official FDA drug label sections used in safety enrichment.
class OpenFdaLabelClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    def fetch_label_by_rxcui(self, rxcui: str) -> dict | None:
        return self._search_label(f'openfda.rxcui:"{rxcui}"')

    def fetch_label_by_name(self, medication_name: str) -> dict | None:
        sanitized_name = medication_name.replace('"', "").strip()
        if not sanitized_name:
            return None
        return self._search_label(f'openfda.generic_name:"{sanitized_name}"')

    def _search_label(self, query: str) -> dict | None:
        params = urlencode({"search": query, "limit": 1})
        url = f"{self._base_url}/drug/label.json?{params}"

        try:
            with urlopen(url, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, ValueError):
            return None

        results = payload.get("results", [])
        return results[0] if results else None
