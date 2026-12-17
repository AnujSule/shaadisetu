"""API response and request schemas."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check payload for GET /api/v1/health."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    storage_backend: str
    python_version: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
