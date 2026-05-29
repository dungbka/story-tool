"""Google Cloud Application Default Credentials helpers."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import google.auth
import google.auth.transport.requests
from google.auth.exceptions import DefaultCredentialsError

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@contextmanager
def adc_user_credentials_context():
    """
    Prefer gcloud user ADC (gcloud auth application-default login).

    Temporarily ignores GOOGLE_APPLICATION_CREDENTIALS when set to a service
    account JSON (e.g. from sheets_client.py) that lacks Vertex image permissions.
    """
    saved = os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = saved


def get_access_token() -> str:
    try:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
    except DefaultCredentialsError as exc:
        raise RuntimeError(
            "No Application Default Credentials. Run:\n"
            "  gcloud auth application-default login\n"
            "  gcloud auth application-default set-quota-project YOUR_PROJECT_ID"
        ) from exc
    credentials.refresh(google.auth.transport.requests.Request())
    if not credentials.token:
        raise RuntimeError("Failed to obtain access token from ADC")
    return credentials.token


def resolve_project(explicit: str | None, *, access_token: str) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    for key in ("GOOGLE_CLOUD_PROJECT", "GCP_PROJECT", "GCLOUD_PROJECT"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    raise RuntimeError(
        "GOOGLE_CLOUD_PROJECT not set. Add it to .env or pass --project."
    )
