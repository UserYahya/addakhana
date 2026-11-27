"""Creating and delivering notifications (email and SMS)."""
import hashlib
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone
from django.utils.html import linebreaks, urlize
from django_q.tasks import async_task

from apps.core import bangla
from apps.core.logging import get_logger
from apps.core.models import SiteSettings

from . import messages as msgs
from .models import Delivery, Notification, OtpCode, SmsUsage
from .providers import send_email, sms_provider
from .sms import mask_phone, segment_info

log = get_logger("notify")


def tool_url(path: str) -> str:
    return f"{settings.TOOL_URL}{path}"


# --- creating notifications -------------------------------------------------


def notify(
    kind: str,
    audience: str,
    event=None,
    user=None,
    email: bool = True,
    sms: bool = False,
    message: str = "",
    created_by=None,
    community=None,
    transactional: bool | None = None,
    personal_links: bool = False,
    context: dict | None = None,
    email_body: str = "",
    sms_body: str = "",
) -> Notification:
    if transactional is None:
        transactional = kind not in msgs.PROMOTIONAL_KINDS
    ctx = dict(context or {})
    if message:
        ctx["message"] = message
    n = Notification.objects.create(
        kind=kind,
        audience=audience,
        event=event,
        user=user,
        community=community or (event.community if event else None),
        send_email=email,
        send_sms=sms,
        transactional=transactional,
        personal_links=personal_links,
        context=ctx,
        email_body=email_body,
        sms_body=sms_body,
        created_by=created_by if (created_by and created_by.is_authenticated) else None,
    )
    transaction.on_commit(lambda: async_task("apps.notify.services.deliver", n.pk, task_name=f"notify-{n.pk}"))
    return n


# --- recipients -----------------------------------------------------------


def recipients(n: Notification):
    from apps.accounts.models import User
    from apps.communities.models import Ban, CommunityRole
    from apps.events.models import Registration

    event = n.event
    if n.audience == Notification.Audience.USER:
        qs = User.objects.filter(pk=n.user_id)
    elif n.audience in (Notification.Audience.MEMBERS, Notification.Audience.UNANSWERED):
        ids = set()
        for community in event.organiser_communities():
            ids |= set(community.active_members().values_list("pk", flat=True))
        ids |= set(event.extra_invitees.values_list("pk", flat=True))
        qs = User.objects.filter(pk__in=ids)
        if n.audience == Notification.Audience.UNANSWERED:
            qs = qs.exclude(registrations__event=event)
    elif n.audience == Notification.Audience.REGISTRANTS:
        qs = User.objects.filter(registrations__event=event, registrations__status__in=Registration.ACTIVE)
    elif n.audience == Notification.Audience.CONFIRMED:
        qs = User.objects.filter(registrations__event=event, registrations__status=Registration.Status.CONFIRMED)
    elif n.audience == Notification.Audience.COORDINATORS:
        community = n.community or event.community
        qs = User.objects.filter(community_roles__community=community)
    else:
        qs = User.objects.none()
    banned = Ban.active().filter(community__isnull=True).values_list("user_id", flat=True)
    return list(qs.filter(is_active=True).exclude(pk__in=banned).distinct())


def wants(user, kind: str, channel: str) -> bool:
    if kind in msgs.PROMOTIONAL_KINDS:
        return user.notify_new_email if channel == "email" else user.notify_new_sms
    if kind in msgs.UPDATE_KINDS:
        return user.notify_updates_email if channel == "email" else user.notify_updates_sms
    return True


# --- message context ------------------------------------------------------------


def invite_link(event, user) -> str:
    from apps.events.links import invite_token

    return tool_url(reverse("events:invite", args=[invite_token(event, user)]))


def build_context(n: Notification, user) -> dict:
    site = SiteSettings.get()
    ctx = {"tool": site.tool_name, "name": user.name, **(n.context or {})}
    event = n.event
    if event:
        start = timezone.localtime(event.start_at)
        ctx.update(
            {
                "title": event.title,
                "short_title": event.title if len(event.title) <= 40 else event.title[:38] + "…",
                "community": event.community.name,
                "date": bangla.bn_date(start),
                "date_short": bangla.bn_date_short(start),
                "time": bangla.bn_time(start),
            }
        )
        if "link" not in ctx:
            if n.personal_links:
                ctx["link"] = invite_link(event, user)
            elif n.kind in ("confirmation", "promoted", "reminder"):
                ctx["link"] = tool_url(reverse("events:ticket", args=[event.slug]))
            else:
                ctx["link"] = tool_url(event.get_absolute_url())
    elif n.community and "community" not in ctx:
        ctx["community"] = n.community.name
    ctx.setdefault("link", tool_url("/"))
    return ctx


def compose(n: Notification, user, channel: str) -> tuple[str, str]:
    subject_t, body_t = msgs.template_for(n.kind, channel)
    if channel == "email" and n.email_body:
        body_t = n.email_body
    if channel == "sms" and n.sms_body:
        body_t = n.sms_body
    ctx = build_context(n, user)
    return msgs.render(subject_t, ctx), msgs.render(body_t, ctx)


def email_html(text: str) -> str:
    body = urlize(linebreaks(text))
    return (
        '<div style="font-family:\'Noto Sans Bengali\',Arial,sans-serif;font-size:15px;line-height:1.7;color:#202122;max-width:560px">'
        f"{body}</div>"
    )


def attachments_for(n: Notification, user) -> list:
    if not n.event or n.kind not in ("confirmation", "promoted", "change", "reminder"):
        return []
    from apps.events.ics import build_ics

    return [("addakhana.ics", build_ics(n.event, include_location=True), "text/calendar")]


# --- quiet hours and quotas -------------------------------------------------


def in_quiet_hours(site, moment: datetime | None = None) -> bool:
    now = timezone.localtime(moment or timezone.now()).time()
    start, end = site.sms_quiet_start, site.sms_quiet_end
    if start <= end:
        return start <= now < end
    return now >= start or now < end


def next_quiet_end(site, moment: datetime | None = None) -> datetime:
    now = timezone.localtime(moment or timezone.now())
    candidate = now.replace(hour=site.sms_quiet_end.hour, minute=site.sms_quiet_end.minute, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def month_key(moment=None) -> str:
    return timezone.localtime(moment or timezone.now()).strftime("%Y-%m")


def sms_used(community) -> int:
    row = SmsUsage.objects.filter(community=community, month=month_key()).first()
    return row.segments if row else 0


def sms_remaining(community) -> int | None:
    if community is None:
        return None
    return max(community.sms_monthly_quota - sms_used(community), 0)


def add_sms_usage(community, segments: int):
    if not segments:
        return
    row, _ = SmsUsage.objects.get_or_create(community=community, month=month_key())
    SmsUsage.objects.filter(pk=row.pk).update(segments=F("segments") + segments)


def estimate_sms(event, audience: str, kind: str) -> dict:
    """Recipient count, segments and cost for the compose screens."""
    site = SiteSettings.get()
    n = Notification(event=event, kind=kind, audience=audience, community=event.community, personal_links=kind in msgs.PROMOTIONAL_KINDS)
    users = recipients(n)
    with_phone = [u for u in users if u.phone and wants(u, kind, "sms")]
    sample = ""
    segments = 0
    if with_phone:
        _, sample = compose(n, with_phone[0], "sms")
        segments = segment_info(sample)["segments"] * len(with_phone)
    return {
        "recipients": len(users),
        "with_phone": len(with_phone),
        "segments": segments,
        "cost": round(float(site.sms_cost_per_segment) * segments, 2),
        "remaining": sms_remaining(event.community),
        "sample": sample,
    }


# --- delivery -----------------------------------------------------------------


def deliver(notification_id: int):
    n = Notification.objects.select_related("event", "community").filter(pk=notification_id).first()
    if not n or n.status == Notification.Status.DONE:
        return
    site = SiteSettings.get()
    if n.send_sms and not n.transactional and in_quiet_hours(site):
        n.status = Notification.Status.DEFERRED
        n.scheduled_for = next_quiet_end(site)
        n.save(update_fields=["status", "scheduled_for"])
        log.info("Notification %s deferred to %s (quiet hours)", n.pk, n.scheduled_for)
        return
    n.status = Notification.Status.SENDING
    n.save(update_fields=["status"])
    try:
        users = recipients(n)
        if n.send_email:
            _deliver_email(n, site, users)
        if n.send_sms:
            _deliver_sms(n, site, users)
        n.status = Notification.Status.DONE
    except Exception as exc:  # noqa: BLE001
        log.exception("Notification %s failed", n.pk)
        n.status = Notification.Status.FAILED
        n.error = str(exc)[:1000]
    n.save(update_fields=["status", "error"])


def _deliver_email(n, site, users):
    for user in users:
        delivery, _ = Delivery.objects.get_or_create(notification=n, user=user, channel="email")
        if delivery.status in (Delivery.Status.SENT, Delivery.Status.DELIVERED):
            continue
        to = user.contact_email
        if not to or user.email_bounced or not wants(user, n.kind, "email"):
            delivery.status = Delivery.Status.SKIPPED
            delivery.save(update_fields=["status"])
            continue
        subject, body = compose(n, user, "email")
        result, provider = send_email(site, to, subject, body, email_html(body), attachments_for(n, user), n.transactional)
        delivery.attempts += 1
        delivery.provider = provider
        delivery.recipient_masked = to[:1] + "***@" + to.split("@")[-1]
        delivery.provider_id = result.provider_id
        delivery.status = Delivery.Status.SENT if result.ok else Delivery.Status.FAILED
        delivery.error = result.error
        delivery.save()


def _deliver_sms(n, site, users):
    provider = sms_provider(site)
    pending = []
    for user in users:
        delivery, _ = Delivery.objects.get_or_create(notification=n, user=user, channel="sms")
        if delivery.status in (Delivery.Status.SENT, Delivery.Status.DELIVERED):
            continue
        if provider is None or not user.phone or not wants(user, n.kind, "sms"):
            delivery.status = Delivery.Status.SKIPPED
            delivery.save(update_fields=["status"])
            continue
        _, text = compose(n, user, "sms")
        if not text:
            delivery.status = Delivery.Status.SKIPPED
            delivery.save(update_fields=["status"])
            continue
        pending.append((delivery, user.phone, text))
    if not pending:
        return
    community = n.community
    needed = sum(segment_info(text)["segments"] for _, _, text in pending)
    remaining = sms_remaining(community)
    if remaining is not None and needed > remaining and not n.transactional:
        for delivery, _, _ in pending:
            delivery.status = Delivery.Status.BLOCKED
            delivery.error = f"quota: needs {needed}, remaining {remaining}"
            delivery.save(update_fields=["status", "error"])
        log.warning("SMS for notification %s blocked by quota (%s > %s)", n.pk, needed, remaining)
        return
    if n.transactional:
        results = [provider.send_one(phone, text, True) for _, phone, text in pending]
    else:
        results = provider.send_many([(phone, text) for _, phone, text in pending], False)
    used = 0
    for (delivery, phone, _), result in zip(pending, results):
        delivery.attempts += 1
        delivery.provider = provider.name
        delivery.recipient_masked = mask_phone(phone)
        delivery.provider_id = result.provider_id
        delivery.segments = result.segments
        delivery.status = Delivery.Status.SENT if result.ok else Delivery.Status.FAILED
        delivery.error = result.error
        delivery.save()
        if result.ok:
            used += result.segments
    add_sms_usage(community, used)


# --- phone verification (OTP) --------------------------------------------------


def _hash(code: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{code}".encode()).hexdigest()


def send_otp(user) -> bool:
    site = SiteSettings.get()
    provider = sms_provider(site)
    if provider is None or not user.phone:
        return False
    recent = OtpCode.objects.filter(user=user, created_at__gte=timezone.now() - timedelta(hours=1)).count()
    if recent >= 3:
        return False
    code = f"{secrets.randbelow(1_000_000):06d}"
    OtpCode.objects.filter(user=user).delete()
    OtpCode.objects.create(user=user, code_hash=_hash(code), phone=user.phone, expires_at=timezone.now() + timedelta(minutes=10))
    _, text = msgs.template_for("otp", "sms")
    result = provider.send_one(user.phone, msgs.render(text, {"code": code}), True)
    return result.ok


def verify_otp(user, code: str) -> bool:
    otp = OtpCode.objects.filter(user=user, expires_at__gt=timezone.now()).first()
    if not otp or otp.phone != user.phone:
        return False
    otp.attempts += 1
    otp.save(update_fields=["attempts"])
    if otp.attempts > 5:
        otp.delete()
        return False
    if secrets.compare_digest(otp.code_hash, _hash(code.strip())):
        otp.delete()
        user.phone_verified_at = timezone.now()
        user.save(update_fields=["phone_verified_at"])
        return True
    return False
