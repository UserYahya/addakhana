"""Codex icons, rendered inline on the server (the icon set never ships to the browser)."""
import json
from functools import lru_cache
from pathlib import Path

from django.utils.html import format_html
from django.utils.safestring import mark_safe

_DATA = Path(__file__).parent / "data" / "codex-icons.json"


@lru_cache(maxsize=1)
def _icons() -> dict:
    with open(_DATA, encoding="utf-8") as fh:
        return json.load(fh)


def icon_paths(name: str) -> str:
    value = _icons().get(name)
    if value is None:
        return ""
    if isinstance(value, dict):
        # Variants: {"ltr": ..., "rtl": ...}, {"shouldFlip": true, "ltr": ...} or {"langCodeMap": ..., "default": ...}
        value = value.get("ltr") or value.get("default") or next((v for v in value.values() if isinstance(v, str)), "")
        if isinstance(value, dict):
            value = value.get("ltr") or value.get("default") or ""
    return value


def render_icon(name: str, size: int = 20, label: str = "", css_class: str = "ak-icon") -> str:
    paths = icon_paths(name)
    if not paths:
        return ""
    aria = format_html('role="img" aria-label="{}"', label) if label else mark_safe('aria-hidden="true"')
    return format_html(
        '<svg class="{}" width="{}" height="{}" viewBox="0 0 20 20" fill="currentColor" focusable="false" {}>{}</svg>',
        css_class,
        size,
        size,
        aria,
        mark_safe(paths),
    )
