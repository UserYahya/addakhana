"""Signed one-click links for email and SMS (bound to one member and one event)."""
from django.core import signing

SALT = "addakhana.invite"
MAX_AGE = 30 * 24 * 3600


def invite_token(event, user) -> str:
    return signing.dumps({"e": event.pk, "u": user.pk}, salt=SALT, compress=True)


def read_invite_token(token: str) -> tuple[int, int] | None:
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:
        return None
    return data.get("e"), data.get("u")
