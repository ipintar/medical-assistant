from dataclasses import dataclass
import os


@dataclass(frozen=True)
# Centralized runtime configuration loaded from environment variables.
class ApplicationProperties:
    openai_api_key: str
    openai_model: str
    rxnav_base_url: str
    openfda_base_url: str
    callback_timeout_seconds: int


def load_application_properties() -> ApplicationProperties:
    return ApplicationProperties(
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        rxnav_base_url=os.getenv("RXNAV_BASE_URL", "https://rxnav.nlm.nih.gov/REST"),
        openfda_base_url=os.getenv("OPENFDA_BASE_URL", "https://api.fda.gov"),
        callback_timeout_seconds=int(os.getenv("CALLBACK_TIMEOUT_SECONDS", "30")),
    )
