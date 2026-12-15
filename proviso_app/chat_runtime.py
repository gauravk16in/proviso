"""Configuration for the signed-in, HTTPS Chat staging target."""
import os
import re
from urllib.parse import urlsplit


def hosted():
    return os.getenv("PROVISO_HOSTED_CHAT") == "1"


def configured_origin():
    value = os.getenv("PROVISO_PUBLIC_ORIGIN", "")
    parts = urlsplit(value)
    if parts.scheme == "https" and parts.hostname and value == f"https://{parts.netloc}" and not parts.username:
        return value
    return None


def model():
    value = os.getenv("PROVISO_GEMINI_MODEL", "")
    return value if re.fullmatch(r"gemini-[a-zA-Z0-9.-]{2,80}", value) else None


def configured():
    return bool(configured_origin() and model() and os.getenv("GEMINI_API_KEY") and os.getenv("PROVISO_MATTERS_DB"))
