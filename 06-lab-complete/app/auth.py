"""
API key authentication (criterion 6): header X-API-Key must equal AGENT_API_KEY, else 401.
"""
import secrets

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """FastAPI dependency for protected routes."""
    expected = settings.agent_api_key
    # Fails closed when no key is configured.
    # compare_digest takes the same time wherever the first wrong character is,
    # and it needs bytes to accept non-ASCII input without crashing.
    if not expected or not api_key or not secrets.compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    return api_key
