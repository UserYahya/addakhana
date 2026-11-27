"""Email (Brevo, Toolforge relay, console) and SMS (MiM, console) providers."""
import base64
import time
from dataclasses import dataclass

import httpx
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

from apps.core.logging import get_logger, redact

from .sms import mask_phone, segment_info

log = get_logger("notify")


@dataclass
class SendResult:
    ok: bool
    provider_id: str = ""
    segments: int = 0
    error: str = ""


# --- Email -----------------------------------------------------------------


class DjangoEmail:
    """Uses Django's configured EMAIL_BACKEND (console in development, locmem in tests)."""

    name = "console"

    def __init__(self, site):
        self.site = site

    def from_header(self):
        address = self.site.email_from_address or settings.DEFAULT_FROM_EMAIL
        return f"{self.site.email_from_name} <{address}>"

    def connection(self):
        return get_connection()

    def send(self, to, subject, text, html=None, attachments=()) -> SendResult:
        try:
            msg = EmailMultiAlternatives(subject, text, self.from_header(), [to], connection=self.connection())
            if html:
                msg.attach_alternative(html, "text/html")
            for name, content, mimetype in attachments:
                msg.attach(name, content, mimetype)
            msg.send()
            return SendResult(True)
        except Exception as exc:  # noqa: BLE001
            log.warning("%s email failed: %s", self.name, exc)
            return SendResult(False, error=str(exc)[:300])


class ToolforgeEmail(DjangoEmail):
    name = "toolforge"

    def from_header(self):
        address = self.site.toolforge_from_address or settings.DEFAULT_FROM_EMAIL
        return f"{self.site.email_from_name} <{address}>"

    def connection(self):
        return get_connection(
            "django.core.mail.backends.smtp.EmailBackend",
            host=self.site.toolforge_smtp_host,
            port=self.site.toolforge_smtp_port,
            use_tls=False,
            timeout=20,
        )


class BrevoEmail:
    name = "brevo"
    url = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, site):
        self.site = site

    def send(self, to, subject, text, html=None, attachments=()) -> SendResult:
        if not (self.site.brevo_api_key and self.site.email_from_address):
            return SendResult(False, error="Brevo is not configured")
        payload = {
            "sender": {"name": self.site.email_from_name, "email": self.site.email_from_address},
            "to": [{"email": to}],
            "subject": subject,
            "textContent": text,
        }
        if html:
            payload["htmlContent"] = html
        if attachments:
            payload["attachment"] = [
                {"name": name, "content": base64.b64encode(content if isinstance(content, bytes) else content.encode()).decode()}
                for name, content, _mimetype in attachments
            ]
        try:
            with httpx.Client(timeout=20, headers={"User-Agent": settings.USER_AGENT}) as client:
                resp = client.post(self.url, json=payload, headers={"api-key": self.site.brevo_api_key, "accept": "application/json"})
        except httpx.HTTPError as exc:
            log.warning("Brevo request failed: %s", exc)
            return SendResult(False, error=str(exc)[:300])
        if resp.status_code in (200, 201, 202):
            return SendResult(True, provider_id=resp.json().get("messageId", ""))
        log.warning("Brevo rejected email: HTTP %s %s", resp.status_code, redact(resp.text[:300]))
        return SendResult(False, error=f"HTTP {resp.status_code}")

    def account(self) -> dict | None:
        try:
            with httpx.Client(timeout=15, headers={"User-Agent": settings.USER_AGENT}) as client:
                resp = client.get("https://api.brevo.com/v3/account", headers={"api-key": self.site.brevo_api_key})
            return resp.json() if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None


def email_providers(site, transactional: bool) -> list:
    primary = {"brevo": BrevoEmail, "toolforge": ToolforgeEmail}.get(site.email_provider, DjangoEmail)(site)
    chain = [primary]
    if transactional and site.transactional_fallback_to_toolforge and primary.name == "brevo":
        chain.append(ToolforgeEmail(site))
    return chain


def send_email(site, to, subject, text, html=None, attachments=(), transactional=True) -> tuple[SendResult, str]:
    last = SendResult(False, error="no provider")
    for provider in email_providers(site, transactional):
        last = provider.send(to, subject, text, html, attachments)
        if last.ok:
            return last, provider.name
    return last, provider.name


# --- SMS ---------------------------------------------------------------------


class ConsoleSms:
    name = "console"

    def __init__(self, site):
        self.site = site

    def send_one(self, number, text, transactional=True) -> SendResult:
        info = segment_info(text)
        log.info("Console SMS to %s (%s segments): %s", mask_phone(number), info["segments"], text)
        return SendResult(True, provider_id=f"console-{int(time.time() * 1000)}", segments=info["segments"])

    def send_many(self, items, transactional=False) -> list[SendResult]:
        return [self.send_one(number, text, transactional) for number, text in items]

    def balance(self):
        return None

    def delivery_status(self, tracking_id, number):
        return "DELIVERED"


class MimSms:
    """MiM SMS API v2.1 (https://apidoc.mimsms.com). Errors come back as HTTP 200 with statusCode in the body."""

    name = "mim"
    base = "https://api.mimsms.com"
    batch_size = 1000

    def __init__(self, site):
        self.site = site

    def _post(self, path: str, payload: dict) -> dict:
        body = {"apiKey": self.site.mim_api_key, "userName": self.site.mim_username, **payload}
        with httpx.Client(timeout=30, headers={"User-Agent": settings.USER_AGENT}) as client:
            resp = client.post(f"{self.base}{path}", json=body)
        try:
            data = resp.json()
        except ValueError:
            data = {"statusCode": str(resp.status_code), "responseResult": resp.text[:200]}
        log.info("MiM %s → HTTP %s statusCode %s", path, resp.status_code, data.get("statusCode"))
        return data

    @staticmethod
    def _flatten(items):
        for item in items or []:
            if isinstance(item, list):
                yield from MimSms._flatten(item)
            elif isinstance(item, dict):
                yield item

    def send_one(self, number, text, transactional=True) -> SendResult:
        try:
            data = self._post(
                "/api/V2/SMS",
                {
                    "senderName": self.site.mim_sender_id,
                    "transactionType": "T" if transactional else "P",
                    "mobileNumber": number,
                    "message": text,
                },
            )
        except httpx.HTTPError as exc:
            return SendResult(False, error=str(exc)[:300])
        if str(data.get("statusCode")) != "200":
            return SendResult(False, error=redact(str(data.get("responseResult") or data.get("status") or "error"))[:300])
        success = next(self._flatten(data.get("success_Data")), {})
        return SendResult(
            True,
            provider_id=str(success.get("trackingId") or data.get("trxnId") or ""),
            segments=int(success.get("sms_Count") or segment_info(text)["segments"]),
        )

    def send_many(self, items, transactional=False) -> list[SendResult]:
        """Different text per number (DSMS), in batches of 1,000."""
        if transactional:
            return [self.send_one(number, text, True) for number, text in items]
        results = []
        for start in range(0, len(items), self.batch_size):
            batch = items[start : start + self.batch_size]
            try:
                data = self._post(
                    "/api/V2/DSMS",
                    {
                        "senderName": self.site.mim_sender_id,
                        "transactionType": "P",
                        "campaignName": "addakhana",
                        "smsData": [{"mobNumber": number, "message": text} for number, text in batch],
                    },
                )
            except httpx.HTTPError as exc:
                results.extend(SendResult(False, error=str(exc)[:300]) for _ in batch)
                continue
            if str(data.get("statusCode")) != "200":
                error = redact(str(data.get("responseResult") or "error"))[:300]
                results.extend(SendResult(False, error=error) for _ in batch)
                continue
            by_number = {str(s.get("mobNumber")): s for s in self._flatten(data.get("success_Data"))}
            for number, text in batch:
                s = by_number.get(number)
                if s:
                    results.append(SendResult(True, provider_id=str(s.get("trackingId", "")), segments=int(s.get("sms_Count") or 1)))
                else:
                    results.append(SendResult(False, error="number rejected", segments=segment_info(text)["segments"]))
        return results

    def balance(self):
        try:
            data = self._post("/api/V2/BalanceCheck", {})
        except httpx.HTTPError:
            return None
        if str(data.get("statusCode")) != "200":
            return None
        rows = data.get("data")
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            return str(rows[0].get("balance"))
        return str(data.get("responseResult", ""))

    def delivery_status(self, tracking_id, number):
        try:
            data = self._post("/api/V2/DlrApi", {"mobileNumber": number, "trackingId": tracking_id})
        except httpx.HTTPError:
            return None
        return data.get("operatorStatus")


def sms_provider(site):
    if not site.feature_phone:
        return None
    return {"console": ConsoleSms, "mim": MimSms}.get(site.sms_provider, lambda _site: None)(site)
