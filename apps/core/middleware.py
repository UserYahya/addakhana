import uuid

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from .logging import set_request_context


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid.uuid4().hex[:12]
        user_id = request.user.pk if getattr(request, "user", None) and request.user.is_authenticated else None
        set_request_context(request.request_id, user_id, request.path)
        try:
            response = self.get_response(request)
        finally:
            set_request_context("", None, "")
        response["X-Request-Id"] = request.request_id
        return response


class SecurityHeadersMiddleware:
    """Strict CSP: no third-party origins (Toolforge's Cross Site Policy)."""

    CSP = "; ".join(
        [
            "default-src 'self'",
            "img-src 'self' data: https://upload.wikimedia.org https://thumb.wikimedia.org",
            "style-src 'self' 'unsafe-inline'",
            "script-src 'self'",
            "font-src 'self'",
            "connect-src 'self'",
            "frame-ancestors 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "object-src 'none'",
        ]
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        return response


class OnboardingMiddleware:
    """Send logged-in users to onboarding until they have accepted the agreements."""

    ALLOWED_PREFIXES = ("/accounts/", "/static/", "/privacy/", "/conduct/", "/i/", "/hooks/", "/django-admin/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not request.path.startswith(self.ALLOWED_PREFIXES):
            from .models import SiteSettings

            if user.agreements_version < SiteSettings.get().agreements_version:
                return redirect(f"{reverse('accounts:onboarding')}?next={request.get_full_path()}")
        return self.get_response(request)


def tool_url(path: str) -> str:
    return f"{settings.TOOL_URL}{path}"
