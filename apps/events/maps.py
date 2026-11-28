"""Map links for event venues (Google Maps or OpenStreetMap only)."""
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

_GOOGLE_HOSTS = {"google.com", "www.google.com", "google.com.bd", "www.google.com.bd"}
_OSM_HOSTS = {"openstreetmap.org", "www.openstreetmap.org", "osm.org"}
ERROR = "গুগল ম্যাপ বা ওপেনস্ট্রিটম্যাপের লিংক দিন, যেমন https://maps.app.goo.gl/…"


def clean_map_url(value: str) -> str:
    """Return a safe https map link, or "" for an empty value. Raises ValidationError otherwise."""
    value = (value or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    if len(value) > 500 or any(ch.isspace() for ch in value):
        raise ValidationError(ERROR)
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        bad = parts.scheme.lower() != "https" or parts.username or parts.password or parts.port
    except ValueError:  # e.g. "javascript:alert(1)" read as host "javascript", port "alert(1)"
        raise ValidationError(ERROR) from None
    if bad:
        raise ValidationError(ERROR)
    path = parts.path or "/"
    allowed = (
        host == "maps.app.goo.gl"
        or host == "maps.google.com"
        or (host == "goo.gl" and path.startswith("/maps"))
        or (host in _GOOGLE_HOSTS and path.startswith("/maps"))
        or host in _OSM_HOSTS
    )
    if not allowed:
        raise ValidationError(ERROR)
    return value
