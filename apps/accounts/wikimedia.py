"""Wikimedia OAuth 2.0 and account lookups (PLAN.md §2.4)."""
import base64
import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.core.logging import get_logger

log = get_logger("wikimedia")


class OAuthError(Exception):
    pass


def http_client(token: str | None = None, timeout: float = 20) -> httpx.Client:
    headers = {"User-Agent": settings.USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(timeout=timeout, headers=headers, follow_redirects=False)


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{settings.WIKI_REST}/oauth2/authorize?{query}"


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str, verifier: str) -> dict:
    with http_client() as client:
        resp = client.post(
            f"{settings.WIKI_REST}/oauth2/access_token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "client_secret": client_secret,
                "code_verifier": verifier,
            },
        )
    if resp.status_code != 200:
        log.warning("OAuth token exchange failed: HTTP %s %s", resp.status_code, resp.text[:300])
        raise OAuthError("token exchange failed")
    data = resp.json()
    if "access_token" not in data:
        raise OAuthError("no access token")
    data["expires_at"] = (timezone.now() + timedelta(seconds=int(data.get("expires_in", 3600)) - 60)).isoformat()
    return data


def fetch_profile(access_token: str) -> dict:
    with http_client(access_token) as client:
        resp = client.get(f"{settings.WIKI_REST}/oauth2/resource/profile")
    if resp.status_code != 200:
        log.warning("OAuth profile request failed: HTTP %s", resp.status_code)
        raise OAuthError("profile request failed")
    return resp.json()


@dataclass
class AccountCheck:
    """Result of checking a username against the global (SUL) account."""

    query: str
    username: str = ""
    exists: bool = False
    central_id: int | None = None
    editcount: int | None = None
    registration: datetime | None = None
    home: str = ""
    locked: bool = False
    flags: list[str] = field(default_factory=list)
    already_member: bool = False

    @property
    def ok(self) -> bool:
        return self.exists and not self.locked

    @property
    def age_days(self) -> int | None:
        if not self.registration:
            return None
        return (timezone.now() - self.registration).days


def global_user_info(username: str | None = None, central_id: int | None = None) -> AccountCheck:
    from apps.accounts.models import normalize_username

    query = username or str(central_id)
    params = {
        "action": "query",
        "meta": "globaluserinfo",
        "guiprop": "editcount",
        "format": "json",
        "formatversion": "2",
    }
    if central_id:
        params["guiid"] = str(central_id)
    else:
        params["guiuser"] = normalize_username(username or "")
    result = AccountCheck(query=query)
    try:
        with http_client() as client:
            resp = client.get(settings.META_API, params=params)
        resp.raise_for_status()
        info = resp.json().get("query", {}).get("globaluserinfo", {})
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("globaluserinfo lookup failed for %s: %s", query, exc)
        result.flags.append("lookup_failed")
        return result
    if info.get("missing") or "id" not in info:
        result.flags.append("missing")
        return result
    result.exists = True
    result.username = info.get("name", "")
    result.central_id = int(info["id"])
    result.editcount = info.get("editcount")
    result.home = info.get("home", "")
    reg = info.get("registration")
    result.registration = parse_datetime(reg) if reg else None
    result.locked = bool(info.get("locked"))
    if result.locked:
        result.flags.append("locked")
    if result.age_days is not None and result.age_days < 30:
        result.flags.append("new_account")
    if result.editcount is not None and result.editcount < 10:
        result.flags.append("few_edits")
    return result


FLAG_LABELS = {
    "missing": "অ্যাকাউন্ট পাওয়া যায়নি",
    "locked": "বৈশ্বিকভাবে অবরুদ্ধ (locked)",
    "new_account": "অ্যাকাউন্ট ৩০ দিনের কম পুরোনো",
    "few_edits": "১০টির কম সম্পাদনা",
    "lookup_failed": "যাচাই করা যায়নি, পরে আবার চেষ্টা করুন",
}


def apply_check_to_user(user, check: AccountCheck):
    user.global_editcount = check.editcount
    user.global_registration = check.registration
    user.home_wiki = check.home
    user.locked = check.locked
    user.account_checked_at = timezone.now()
