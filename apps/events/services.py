"""Registration, waitlists, publishing, changes and the event lifecycle."""
from datetime import datetime
from datetime import timezone as dt_timezone

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.core import bangla
from apps.core.audit import audit
from apps.core.logging import get_logger
from apps.notify.services import notify, tool_url

from .models import Answer, Event, EventRevision, Registration

log = get_logger("events")

CRITICAL_FIELDS = ("start_at", "end_at", "venue_name", "area", "address", "online_details", "mode")


class RegistrationClosed(Exception):
    pass


class EventFull(Exception):
    pass


def _send_status_message(reg: Registration):
    kind = {
        Registration.Status.CONFIRMED: "confirmation",
        Registration.Status.WAITLISTED: "waitlisted",
        Registration.Status.PENDING: "pending",
    }.get(reg.status)
    if kind:
        notify(kind, "user", event=reg.event, user=reg.user, email=True, sms=kind == "confirmation")


@transaction.atomic
def register(event: Event, user, answers: dict | None = None, publish_name: bool = True, source: str = "web") -> Registration:
    event = Event.objects.select_for_update().get(pk=event.pk)
    reg = Registration.objects.filter(event=event, user=user).first()
    if reg and reg.is_active:
        return reg
    if not event.registration_open:
        raise RegistrationClosed
    if event.approval_required:
        status = Registration.Status.PENDING
    elif event.capacity and event.confirmed_count >= event.capacity:
        if not event.waitlist:
            raise EventFull
        status = Registration.Status.WAITLISTED
    else:
        status = Registration.Status.CONFIRMED
    if reg is None:
        reg = Registration(event=event, user=user)
    reg.status = status
    reg.publish_name = publish_name
    reg.source = source
    reg.photo_consent = user.photo_consent
    reg.save()
    for question_id, value in (answers or {}).items():
        Answer.objects.update_or_create(registration=reg, question_id=question_id, defaults={"value": value})
    audit(user, "registration.create", reg, event.community, status=status, source=source)
    _send_status_message(reg)
    return reg


@transaction.atomic
def decline(event: Event, user) -> Registration:
    reg, _ = Registration.objects.get_or_create(event=event, user=user, defaults={"status": Registration.Status.DECLINED})
    was_confirmed = reg.status == Registration.Status.CONFIRMED
    reg.status = Registration.Status.DECLINED
    reg.save(update_fields=["status", "updated_at"])
    if was_confirmed:
        promote_waitlist(event)
    return reg


@transaction.atomic
def cancel_registration(reg: Registration, by=None) -> Registration:
    was_confirmed = reg.status == Registration.Status.CONFIRMED
    reg.status = Registration.Status.CANCELLED
    reg.save(update_fields=["status", "updated_at"])
    audit(by or reg.user, "registration.cancel", reg, reg.event.community)
    if was_confirmed:
        promote_waitlist(reg.event)
    return reg


def promote_waitlist(event: Event):
    if event.capacity is None:
        candidates = event.registrations.filter(status=Registration.Status.WAITLISTED)
    else:
        free = event.capacity - event.confirmed_count
        if free <= 0:
            return
        candidates = event.registrations.filter(status=Registration.Status.WAITLISTED).order_by("created_at")[:free]
    for reg in candidates:
        reg.status = Registration.Status.CONFIRMED
        reg.save(update_fields=["status", "updated_at"])
        notify("promoted", "user", event=event, user=reg.user, email=True, sms=True)


def decide_pending(reg: Registration, approve: bool, by):
    if approve:
        if reg.event.capacity and reg.event.confirmed_count >= reg.event.capacity:
            reg.status = Registration.Status.WAITLISTED if reg.event.waitlist else Registration.Status.REJECTED
        else:
            reg.status = Registration.Status.CONFIRMED
    else:
        reg.status = Registration.Status.REJECTED
    reg.save(update_fields=["status", "updated_at"])
    audit(by, "registration.decide", reg, reg.event.community, status=reg.status)
    kind = {"confirmed": "confirmation", "waitlisted": "waitlisted", "rejected": "reg_rejected"}[reg.status]
    notify(kind, "user", event=reg.event, user=reg.user, email=True, sms=kind == "confirmation")


def snapshot(event: Event) -> dict:
    out = {}
    for field in CRITICAL_FIELDS:
        value = getattr(event, field)
        if isinstance(value, datetime):
            # Compare instants, not time zones: the database gives UTC, the form gives Dhaka time.
            value = value.astimezone(dt_timezone.utc).isoformat()
        out[field] = value
    return out


def describe_change(changes: dict, event: Event) -> str:
    """A short Bangla sentence for change notices, from an EventRevision's `changes`, e.g.
    'সময় পরিবর্তন: ১২ ডিসেম্বর বিকাল ৩টা → ১৪ ডিসেম্বর বিকাল ৪টা'."""
    from django.utils.dateparse import parse_datetime

    parts = []
    if "start_at" in changes and changes["start_at"].get("from"):
        old_start = parse_datetime(changes["start_at"]["from"])
        parts.append(
            f"সময় পরিবর্তন: {bangla.bn_date_short(old_start)} {bangla.bn_time(old_start)} → "
            f"{bangla.bn_date_short(event.start_at)} {bangla.bn_time(event.start_at)}"
        )
    elif "end_at" in changes:
        parts.append(f"শেষ হবে এখন {bangla.bn_time(event.end_at)}")
    if any(key in changes for key in ("venue_name", "area", "address")):
        parts.append("জায়গা বদলেছে; নতুন ঠিকানা আড্ডাখানায় দেখুন")
    if "online_details" in changes and event.mode != Event.Mode.OFFLINE:
        parts.append("অনলাইনে যোগ দেওয়ার তথ্য বদলেছে")
    if "mode" in changes:
        parts.append(f"আয়োজন এখন {event.mode}")
    if not parts:
        return ""
    return f"{event.title}: " + "। ".join(parts) + "।"


def record_changes(event: Event, before: dict, by) -> EventRevision | None:
    after = snapshot(event)
    diff = {k: {"from": before.get(k), "to": after.get(k)} for k in CRITICAL_FIELDS if before.get(k) != after.get(k)}
    if not diff:
        return None
    # Never store the address itself in the revision log
    for key in ("address", "online_details"):
        if key in diff:
            diff[key] = {"changed": True}
    rev = EventRevision.objects.create(event=event, changed_by=by, changes=diff)
    audit(by, "event.change", event, event.community, fields=sorted(diff))
    return rev


def publish(event: Event, by, notify_email: bool, notify_sms: bool):
    event.status = Event.Status.PUBLISHED
    event.published_at = timezone.now()
    event.save(update_fields=["status", "published_at", "updated_at"])
    audit(by, "event.publish", event, event.community, email=notify_email, sms=notify_sms)
    if notify_email or notify_sms:
        notify(
            "announce",
            "members",
            event=event,
            email=notify_email,
            sms=notify_sms,
            created_by=by,
            personal_links=True,
        )


def cancel_event(event: Event, by, message: str, notify_email: bool, notify_sms: bool):
    event.status = Event.Status.CANCELLED
    event.save(update_fields=["status", "updated_at"])
    audit(by, "event.cancel", event, event.community)
    if notify_email or notify_sms:
        notify("cancel", "registrants", event=event, email=notify_email, sms=notify_sms, message=message, created_by=by)


def conclude_due_events() -> int:
    now = timezone.now()
    count = 0
    for event in Event.objects.filter(status=Event.Status.PUBLISHED, end_at__lte=now):
        event.status = Event.Status.CONCLUDED
        event.concluded_at = now
        event.save(update_fields=["status", "concluded_at", "updated_at"])
        audit(None, "event.conclude", event, event.community)
        notify(
            "wiki_pending",
            "coordinators",
            event=event,
            email=True,
            context={"link": tool_url(reverse("wikisync:review", args=[event.slug]))},
        )
        count += 1
    return count


def submit_proposal(event: Event, by):
    event.status = Event.Status.PROPOSED
    event.proposed_by = event.proposed_by or by
    event.save(update_fields=["status", "proposed_by", "updated_at"])
    audit(by, "proposal.submit", event, event.community)
    notify(
        "proposal_submitted",
        "coordinators",
        event=event,
        email=True,
        context={"proposer": by.name, "link": tool_url(reverse("events:review", args=[event.slug]))},
    )
