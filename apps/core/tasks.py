"""Periodic work. One schedule (`tick`, every 10 minutes) runs everything that is due."""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .logging import get_logger
from .models import AuditLog, Heartbeat, SiteSettings, TechLog

log = get_logger("tasks")


def _due(name: str, every: timedelta) -> bool:
    beat = Heartbeat.objects.filter(name=name).first()
    return beat is None or timezone.now() - beat.last_at >= every


def _beat(name: str, **info):
    Heartbeat.objects.update_or_create(name=name, defaults={"last_at": timezone.now(), "info": info})


def tick():
    results = {}
    for name, every, func in [
        ("conclude", timedelta(minutes=5), run_conclude),
        ("deferred", timedelta(minutes=5), run_deferred_notifications),
        ("reminders", timedelta(minutes=5), run_reminders),
        ("nudges", timedelta(hours=1), run_nudges),
        ("dlr", timedelta(minutes=30), run_delivery_reports),
        ("balance", timedelta(hours=1), run_balance_check),
        ("wiki_check", timedelta(hours=6), run_wiki_checks),
        ("purge", timedelta(hours=24), run_purge),
    ]:
        if not _due(name, every):
            continue
        try:
            results[name] = func()
            _beat(name, result=results[name])
        except Exception:  # noqa: BLE001
            log.exception("Periodic task %s failed", name)
            results[name] = "error"
    _beat("tick", **{k: str(v) for k, v in results.items()})
    return results


def run_conclude():
    from apps.events.services import conclude_due_events

    return conclude_due_events()


def run_deferred_notifications():
    from django_q.tasks import async_task

    from apps.notify.models import Notification

    due = Notification.objects.filter(status=Notification.Status.DEFERRED, scheduled_for__lte=timezone.now())
    count = 0
    for n in due:
        n.status = Notification.Status.QUEUED
        n.save(update_fields=["status"])
        async_task("apps.notify.services.deliver", n.pk)
        count += 1
    return count


def run_reminders():
    """Send each reminder (e.g. 24 h and 3 h before) once per event."""
    from apps.events.models import Event
    from apps.notify.models import Notification
    from apps.notify.services import notify

    site = SiteSettings.get()
    now = timezone.now()
    sent = 0
    for hours in site.reminder_hours_list():
        window_end = now + timedelta(hours=hours)
        for event in Event.objects.filter(status=Event.Status.PUBLISHED, start_at__gt=now, start_at__lte=window_end):
            kind_key = f"reminder-{hours}"
            if Notification.objects.filter(event=event, kind="reminder", context__reminder=kind_key).exists():
                continue
            when = "আগামীকাল" if hours >= 20 else "আজ"
            notify(
                "reminder",
                "confirmed",
                event=event,
                email=True,
                sms=hours <= 6,
                context={"reminder": kind_key, "when": when},
            )
            sent += 1
    return sent


def run_nudges():
    """One 'are you coming?' message to members who have not answered, N days before."""
    from apps.events.models import Event
    from apps.notify.models import Notification
    from apps.notify.services import notify

    site = SiteSettings.get()
    now = timezone.now()
    count = 0
    for event in Event.objects.filter(status=Event.Status.PUBLISHED, start_at__gt=now, start_at__lte=now + timedelta(days=site.nudge_days)):
        if not event.registration_open or Notification.objects.filter(event=event, kind="nudge").exists():
            continue
        notify("nudge", "unanswered", event=event, email=True, sms=False, personal_links=True)
        count += 1
    return count


def run_delivery_reports():
    from apps.notify.models import Delivery
    from apps.notify.providers import sms_provider

    provider = sms_provider(SiteSettings.get())
    if provider is None or provider.name != "mim":
        return 0
    now = timezone.now()
    pending = Delivery.objects.filter(
        channel="sms", status=Delivery.Status.SENT, provider="mim", created_at__lte=now - timedelta(minutes=5), created_at__gte=now - timedelta(days=1)
    ).select_related("user")[:500]
    updated = 0
    for d in pending:
        if not d.user or not d.user.phone or not d.provider_id:
            continue
        status = provider.delivery_status(d.provider_id, d.user.phone)
        if not status:
            continue
        if str(status).upper() == "DELIVERED":
            d.status = Delivery.Status.DELIVERED
        elif str(status).upper() not in ("PENDING", "SENT", "ENROUTE"):
            d.status = Delivery.Status.FAILED
            d.error = str(status)[:300]
        d.save(update_fields=["status", "error"])
        updated += 1
    return updated


def run_balance_check():
    from apps.notify.providers import send_email, sms_provider

    site = SiteSettings.get()
    provider = sms_provider(site)
    if provider is None or provider.name != "mim":
        return None
    balance = provider.balance()
    try:
        low = balance is not None and float(balance) < float(site.sms_low_balance_threshold)
    except ValueError:
        low = False
    if low:
        log.warning("MiM SMS balance is low: %s", balance)
        from apps.accounts.models import User

        for admin in User.objects.filter(is_superuser=True, is_active=True):
            if admin.contact_email:
                send_email(site, admin.contact_email, "আড্ডাখানা: SMS ব্যালান্স কম", f"MiM SMS-এ ব্যালান্স কম: {balance}")
    return balance


def run_wiki_checks():
    """Read the public pages of upcoming events: alert if someone signed up on-wiki or venue text leaked."""
    from apps.events.models import Event
    from apps.wikisync.api import WikiClient, WikiError
    from apps.wikisync.builder import manual_signups

    checked = 0
    events = Event.objects.filter(status=Event.Status.PUBLISHED, wiki_created=True, start_at__gt=timezone.now())
    try:
        with WikiClient() as wiki:
            for event in events[:50]:
                page = wiki.page(event.wiki_title)
                if not page.exists:
                    continue
                checked += 1
                names = manual_signups(page.content)
                if names:
                    log.warning("On-wiki sign-ups on %s: %s", event.wiki_title, ", ".join(names), extra={"context": {"event": event.slug}})
                leaks = [v for v in (event.venue_name, event.area) if v and len(v) > 3 and v in page.content]
                if leaks:
                    log.warning("Venue text visible on the public page %s before the event", event.wiki_title, extra={"context": {"event": event.slug}})
    except WikiError:
        log.warning("Wiki check could not reach the API")
    return checked


def run_purge():
    """Retention: delete sensitive answers, old answers, old logs and OTP codes (PLAN.md §10.4)."""
    from apps.events.models import Answer
    from apps.notify.models import Delivery, OtpCode

    site = SiteSettings.get()
    now = timezone.now()
    sensitive = Answer.objects.filter(
        question__sensitive=True, registration__event__end_at__lt=now - timedelta(days=site.retention_sensitive_days)
    ).delete()[0]
    others = Answer.objects.filter(registration__event__end_at__lt=now - timedelta(days=site.retention_answers_days)).delete()[0]
    logs = TechLog.objects.filter(created_at__lt=now - timedelta(days=site.retention_logs_days)).delete()[0]
    deliveries = Delivery.objects.filter(created_at__lt=now - timedelta(days=site.retention_logs_days)).delete()[0]
    AuditLog.objects.filter(created_at__lt=now - timedelta(days=730)).delete()
    OtpCode.objects.filter(Q(expires_at__lt=now)).delete()
    return {"sensitive": sensitive, "answers": others, "logs": logs, "deliveries": deliveries}
