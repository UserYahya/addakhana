import pytest
from django.core import mail
from django.urls import reverse

from apps.events import services
from apps.events.links import invite_token
from apps.events.models import Event, EventQuestion, Registration
from tests.conftest import make_user


def test_one_click_register_shows_venue_and_ticket(world, login, django_capture_on_commit_callbacks):
    client = login(world["member"])
    event = world["dhaka_event"]
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(reverse("events:register", args=[event.slug]), {"publish_name": "on"})
    assert resp.status_code == 302 and resp["Location"].endswith(f"/e/{event.slug}/ticket/")
    reg = Registration.objects.get(event=event, user=world["member"])
    assert reg.status == "confirmed" and reg.photo_consent == "no"
    ticket = client.get(resp["Location"]).content.decode()
    assert "গোপন ভেন্যু" in ticket and "বাড়ি ১" in ticket and "<svg" in ticket
    assert len(mail.outbox) == 1 and "নিবন্ধন হয়ে গেছে" in mail.outbox[0].subject
    assert mail.outbox[0].attachments  # .ics


def test_required_questions_block_one_click(world, login):
    event = world["dhaka_event"]
    q = EventQuestion.objects.create(event=event, label="খাদ্যাভ্যাস", kind="single", options=["সাধারণ", "নিরামিষ"], required=True, sensitive=True)
    client = login(world["member"])
    resp = client.post(reverse("events:register", args=[event.slug]), {"publish_name": "on"})
    assert resp.status_code == 200  # form shown again
    assert not Registration.objects.filter(event=event).exists()
    resp = client.post(reverse("events:register", args=[event.slug]), {"publish_name": "on", f"q_{q.pk}": "নিরামিষ"})
    assert resp.status_code == 302
    reg = Registration.objects.get(event=event)
    assert reg.answers.get().value == "নিরামিষ"


def test_capacity_waitlist_and_promotion(world, django_capture_on_commit_callbacks):
    event = world["dhaka_event"]
    event.capacity = 1
    event.save()
    other = make_user("Second")
    with django_capture_on_commit_callbacks(execute=True):
        first = services.register(event, world["member"])
        second = services.register(event, other)
    assert first.status == "confirmed" and second.status == "waitlisted"
    with django_capture_on_commit_callbacks(execute=True):
        services.cancel_registration(first)
    second.refresh_from_db()
    assert second.status == "confirmed"
    assert any("আসন নিশ্চিত" in m.subject for m in mail.outbox)


def test_approval_required_makes_pending(world):
    event = world["dhaka_event"]
    event.approval_required = True
    event.save()
    assert services.register(event, world["member"]).status == "pending"


def test_closed_after_start(world):
    event = world["dhaka_event"]
    event.registration_closes_at = event.created_at
    event.save()
    with pytest.raises(services.RegistrationClosed):
        services.register(event, world["member"])


def test_invite_link_registers_without_login(world, client):
    event = world["dhaka_event"]
    resp = client.get(reverse("events:invite", args=[invite_token(event, world["member"])]))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "নিবন্ধন হয়ে গেছে" in body
    assert "গোপন ভেন্যু" not in body  # venue still needs a login
    assert Registration.objects.get(event=event, user=world["member"]).source == "link"


def test_decline_stops_invitation(world, login):
    client = login(world["member"])
    client.post(reverse("events:decline", args=[world["dhaka_event"].slug]))
    home = client.get("/").content.decode()
    assert world["dhaka_event"].title not in home


def test_change_detection_offers_notification(world, login):
    event = world["dhaka_event"]
    services.register(event, world["member"])
    client = login(world["coord"])
    resp = client.get(reverse("events:edit", args=[event.slug]))
    form = resp.context["form"]
    data = {k: v for k, v in form.initial.items() if v is not None and not hasattr(v, "all")}
    data.update(
        {
            "community": event.community_id,
            "kind": event.kind,
            "mode": event.mode,
            "title": event.title,
            "date": event.start_at.date().isoformat(),
            "start_time": "16:00",
            "end_time": "19:00",
            "venue_name": event.venue_name,
            "area": event.area,
            "address": event.address,
            "district": "ঢাকা",
            "division": "ঢাকা",
            "hashtag": "#WikimediaBD",
            "waitlist": "on",
            "venue_registrants_only": "on",
            "show_attendees": "on",
            "q-TOTAL_FORMS": "0",
            "q-INITIAL_FORMS": "0",
            "q-MIN_NUM_FORMS": "0",
            "q-MAX_NUM_FORMS": "1000",
            "action": "save",
        }
    )
    resp = client.post(reverse("events:edit", args=[event.slug]), data)
    assert resp.status_code == 302, resp.context["form"].errors if resp.context else ""
    assert "/notify/" in resp["Location"]
    page = client.get(resp["Location"]).content.decode()
    assert "সময় পরিবর্তন" in page


def test_proposal_flow(world, login, django_capture_on_commit_callbacks):
    event = world["dhaka_event"]
    event.status = Event.Status.DRAFT
    event.proposed_by = world["member"]
    event.save()
    member = login(world["member"])
    with django_capture_on_commit_callbacks(execute=True):
        member.post(reverse("events:submit", args=[event.slug]))
    event.refresh_from_db()
    assert event.status == "proposed"
    assert any("নতুন প্রস্তাব" in m.subject for m in mail.outbox)
    coord = login(world["coord"])
    with django_capture_on_commit_callbacks(execute=True):
        resp = coord.post(reverse("events:review", args=[event.slug]), {"decision": "approve", "comment": "চমৎকার", "notify_email": "on"})
    event.refresh_from_db()
    assert event.status == "published" and event.host == world["member"]
    assert resp["Location"].endswith(reverse("wikisync:review", args=[event.slug]))
    assert any("আমন্ত্রণ" in m.subject for m in mail.outbox)


def test_checkin_toggle_and_code(world, login):
    event = world["dhaka_event"]
    reg = services.register(event, world["member"])
    client = login(world["coord"])
    resp = client.post(reverse("events:checkin_toggle", args=[event.slug, reg.pk]), HTTP_X_REQUESTED_WITH="fetch")
    assert resp.json()["attended"] is True and resp.json()["present"] == 1
    client.post(reverse("events:checkin_toggle", args=[event.slug, reg.pk]))
    reg.refresh_from_db()
    assert not reg.attended
    resp = client.post(reverse("events:checkin_code", args=[event.slug]), {"code": f"addakhana:ticket:{event.slug}:{reg.ticket_code}"}, HTTP_X_REQUESTED_WITH="fetch")
    assert resp.json()["ok"] is True
    other = client.post(reverse("events:checkin_code", args=[event.slug]), {"code": "addakhana:ticket:other:ZZZZZZ"}, HTTP_X_REQUESTED_WITH="fetch")
    assert other.json()["ok"] is False


def test_walkin_only_for_members(world, login):
    event = world["dhaka_event"]
    client = login(world["coord"])
    client.post(reverse("events:checkin_walkin", args=[event.slug]), {"username": "Visitor"})
    assert not Registration.objects.filter(event=event, user=world["visitor"]).exists()
    client.post(reverse("events:checkin_walkin", args=[event.slug]), {"username": "Member Dhaka"})
    assert Registration.objects.get(event=event, user=world["member"]).attended


def test_phone_reveal_is_audited(world, login):
    from apps.core.models import AuditLog

    reg = services.register(world["dhaka_event"], world["member"])
    client = login(world["coord"])
    resp = client.post(reverse("events:reveal_phone", args=[world["dhaka_event"].slug, reg.pk]))
    assert resp.json()["phone"] == "01722-222222"
    assert AuditLog.objects.filter(action="phone.reveal", actor=world["coord"]).exists()


def test_removed_member_loses_access_and_registration(world, login):
    from apps.communities.services import remove_member

    event = world["dhaka_event"]
    reg = services.register(event, world["member"])
    remove_member(world["dhaka"], world["member"], world["coord"])
    reg.refresh_from_db()
    assert reg.status == "removed"
    assert login(world["member"]).get(reverse("events:detail", args=[event.slug])).status_code == 404


def test_ticket_qr_is_scalable_with_quiet_zone():
    """Regression: a fixed-size SVG squeezed by CSS got its edges cropped and could not be scanned."""
    import re

    from apps.events.views import qr_svg

    svg = qr_svg("addakhana:ticket:abc:XYZ123")
    head = svg[: svg.index(">")]
    assert 'viewBox="0 0 ' in head and "width=" not in head and "height=" not in head
    size = int(re.search(r'viewBox="0 0 (\d+) \d+"', head).group(1))
    assert (size - 8 - 21) % 4 == 0  # QR side (21 + 4n modules) plus a 4-module quiet zone on each side
