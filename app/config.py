import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    provider: Literal["demo", "azure_layout", "azure_custom"] = "demo"
    api_key: SecretStr = SecretStr("local-demo-key")
    database_path: Path = Path("data/documents.sqlite3")
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    max_pdf_pages: int = Field(default=20, ge=1, le=100)
    classification_threshold: float = Field(default=0.85, ge=0, le=1)
    field_threshold: float = Field(default=0.90, ge=0, le=1)
    azure_document_endpoint: str = ""
    azure_document_key: SecretStr = SecretStr("")
    azure_classifier_id: str = ""
    azure_extraction_models: dict[str, str] = Field(default_factory=dict)
    azure_poll_timeout_seconds: int = Field(default=90, ge=1, le=600)

    @model_validator(mode="after")
    def validate_configuration(self):
        if not self.api_key.get_secret_value():
            raise ValueError("API_KEY must not be empty.")
        if self.provider.startswith("azure"):
            if not self.azure_document_endpoint.startswith("https://"):
                raise ValueError("Azure modes require an HTTPS AZURE_DOCUMENT_ENDPOINT.")
        if self.provider == "azure_custom":
            if not self.azure_classifier_id:
                raise ValueError("AZURE_CLASSIFIER_ID is required for azure_custom.")
            if not all(self.azure_extraction_models.get(k) for k in ("claim", "enrollment", "correspondence")):
                raise ValueError("Configure extraction model IDs for all three document classes.")
        return self

    def pipeline_fingerprint(self) -> str:
        # Changing models/thresholds creates a separate ingestion identity. No secrets enter the hash.
        config = {
            "version": "0.1.0", "provider": self.provider,
            "endpoint": self.azure_document_endpoint,
            "classifier": self.azure_classifier_id, "models": self.azure_extraction_models,
            "classification_threshold": self.classification_threshold,
            "field_threshold": self.field_threshold,
        }
        return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
