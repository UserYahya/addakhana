"""Profile photos from Wikimedia Commons.

Members paste a Commons link (or just the file name). We look the file up once and keep
the address of a small thumbnail; the photo itself stays on Commons and is never copied.
"""
import hashlib
from urllib.parse import parse_qs, quote, unquote, urlsplit

import httpx
from django.conf import settings
from django.core.cache import cache

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Wikimedia serves only standard thumbnail widths (120, 250, 330, 500, …); others are refused.
# 330px is about 30–40 KB for a photo and stays sharp when zoomed in on a face.
THUMB_WIDTH = 330
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml", "image/tiff"}
THUMB_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}
_COMMONS_HOSTS = {"commons.wikimedia.org", "commons.m.wikimedia.org"}
_FILE_PREFIXES = ("file:", "image:", "চিত্র:", "ফাইল:")
_BAD_CHARS = set("#<>[]|{}/\n\t")

MESSAGES = {
    "link": "কমন্সের ছবির লিংক বা ফাইলের নাম দিন, যেমন https://commons.wikimedia.org/wiki/File:…jpg",
    "missing": "উইকিমিডিয়া কমন্সে এই নামে কোনো ছবি পাওয়া গেল না।",
    "type": "এটা ছবির ফাইল নয়। JPG, PNG বা এ রকম কোনো ছবি দিন।",
    "unreachable": "এই মুহূর্তে কমন্সে যোগাযোগ করা যাচ্ছে না। একটু পরে আবার চেষ্টা করুন।",
}


class CommonsError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
        self.message = MESSAGES[code]


def file_title(value: str) -> str | None:
    """The file name from a Commons link, an upload URL, 'File:Name.jpg' or 'Name.jpg'."""
    value = (value or "").strip()
    if not value:
        return None
    if value.startswith("//"):
        value = "https:" + value
    if "://" in value:
        try:
            parts = urlsplit(value)
            host = (parts.hostname or "").lower()
        except ValueError:
            return None
        if parts.fragment.startswith("/media/"):
            # Media viewer links on any wiki: …/wiki/Page#/media/File:Name.jpg
            name = parts.fragment[len("/media/"):]
        elif host in _COMMONS_HOSTS:
            query = parse_qs(parts.query)
            if parts.path.startswith("/wiki/"):
                name = parts.path[len("/wiki/"):]
            elif query.get("title"):
                name = query["title"][0]
            else:
                return None
        elif host in THUMB_HOSTS and "/commons/" in parts.path:
            segments = [s for s in parts.path.split("/") if s]
            # /wikipedia/commons/thumb/a/ab/Name.jpg/330px-Name.jpg  or  /wikipedia/commons/a/ab/Name.jpg
            if "thumb" in segments and len(segments) > segments.index("thumb") + 3:
                name = segments[segments.index("thumb") + 3]
            else:
                name = segments[-1]
        else:
            return None
        name = unquote(name)
    else:
        name = value
    name = " ".join(name.replace("_", " ").split())
    if name.lower().startswith(_FILE_PREFIXES):
        name = name.split(":", 1)[1].strip()
    if not name or "." not in name or len(name) > 240 or any(ch in _BAD_CHARS for ch in name):
        return None
    return name[:1].upper() + name[1:]


def page_url(title: str) -> str:
    return "https://commons.wikimedia.org/wiki/File:" + quote(title.replace(" ", "_"))


def lookup(title: str) -> dict:
    """{'title', 'thumb', 'ratio'} for a Commons image, cached for a day. Raises CommonsError."""
    key = "commons-photo:" + hashlib.sha1(title.encode()).hexdigest()
    found = cache.get(key)
    if found:
        return found
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": f"File:{title}",
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
        "iiurlwidth": str(THUMB_WIDTH),
    }
    try:
        with httpx.Client(timeout=8, headers={"User-Agent": settings.USER_AGENT}) as client:
            resp = client.get(COMMONS_API, params=params)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        raise CommonsError("unreachable") from None
    pages = (data.get("query") or {}).get("pages") or [{}]
    page = pages[0]
    info = (page.get("imageinfo") or [None])[0]
    if page.get("missing") or page.get("invalid") or not info:
        raise CommonsError("missing")
    if info.get("mime") not in IMAGE_TYPES or not info.get("width") or not info.get("height"):
        raise CommonsError("type")
    thumb = (info.get("thumburl") or info.get("url") or "").split("?")[0]
    parts = urlsplit(thumb)
    if parts.scheme != "https" or parts.hostname not in THUMB_HOSTS:
        raise CommonsError("type")
    found = {
        "title": page.get("title", f"File:{title}").split(":", 1)[1],
        "thumb": thumb,
        "ratio": round(info["width"] / info["height"], 4),
    }
    cache.set(key, found, 24 * 3600)
    return found


def crop_box(ratio: float, x: int, y: int, zoom: int) -> dict:
    """Where to place the photo inside a round frame so that point (x%, y%) of the photo sits
    in the middle, zoomed to zoom% of 'just covers the frame'. Values are % of the frame."""
    ratio = ratio if ratio and ratio > 0 else 1.0
    z = min(max(zoom or 100, 100), 300) / 100
    width = z * max(1.0, ratio)
    height = z * max(1.0, 1 / ratio)
    cx = min(max(x if x is not None else 50, 0), 100) / 100
    cy = min(max(y if y is not None else 50, 0), 100) / 100
    left = min(max(0.5 - cx * width, 1 - width), 0.0)
    top = min(max(0.5 - cy * height, 1 - height), 0.0)
    return {"width": width * 100, "height": height * 100, "left": left * 100, "top": top * 100}
