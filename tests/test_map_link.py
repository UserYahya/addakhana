import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.events import services
from apps.events.maps import clean_map_url
from apps.events.models import ChangeRequest, Event, Venue
from apps.wikisync import builder

MAP = "https://maps.app.goo.gl/AbCdEf123"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("", ""),
        ("  https://maps.app.goo.gl/AbCdEf123 ", "https://maps.app.goo.gl/AbCdEf123"),
        ("maps.app.goo.gl/AbCdEf123", "https://maps.app.goo.gl/AbCdEf123"),
        ("https://www.google.com/maps/place/Dhaka/@23.8,90.4,15z", "https://www.google.com/maps/place/Dhaka/@23.8,90.4,15z"),
        ("https://goo.gl/maps/xyz", "https://goo.gl/maps/xyz"),
        ("https://www.openstreetmap.org/#map=17/23.81/90.41", "https://www.openstreetmap.org/#map=17/23.81/90.41"),
    ],
)
def test_accepted_map_links(value, expected):
    assert clean_map_url(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "http://maps.app.goo.gl/AbCdEf123",
        "https://example.org/maps",
        "https://www.google.com/search?q=dhaka",
        "https://maps.app.goo.gl.evil.example/x",
        "https://user@maps.app.goo.gl/x",
        "https://maps.app.goo.gl/a b",
    ],
)
def test_rejected_map_links(value):
    with pytest.raises(ValidationError):
        clean_map_url(value)


def _edit_data(event, **extra):
    data = {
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
    data.update(extra)
    return data


def test_coordinator_adds_map_link_and_saves_it_with_the_venue(world, login):
    event = world["dhaka_event"]
    client = login(world["coord"])
    resp = client.post(reverse("events:edit", args=[event.slug]), _edit_data(event, map_url="maps.app.goo.gl/AbCdEf123", save_venue="on"))
    assert resp.status_code == 302, resp.context["form"].errors if resp.context else ""
    event.refresh_from_db()
    assert event.map_url == MAP
    venue = Venue.objects.get(name=event.venue_name)
    assert venue.map_url == MAP
    # Picking the saved venue for a new event fills in the map link too.
    other = Event.objects.create(community=event.community, title="নতুন আয়োজন", start_at=event.start_at, end_at=event.end_at, status=Event.Status.DRAFT)
    data = _edit_data(other, venue_name="", area="", address="", saved_venue=venue.pk)
    resp = client.post(reverse("events:edit", args=[other.slug]), data)
    assert resp.status_code == 302, resp.context["form"].errors if resp.context else ""
    other.refresh_from_db()
    assert other.map_url == MAP and other.venue_name == venue.name


def test_bad_map_link_is_refused_on_the_form(world, login):
    event = world["dhaka_event"]
    client = login(world["coord"])
    resp = client.post(reverse("events:edit", args=[event.slug]), _edit_data(event, map_url="https://example.org/x"))
    assert resp.status_code == 200
    assert "map_url" in resp.context["form"].errors


def test_map_link_shown_only_to_confirmed_registrants(world, login):
    event = world["dhaka_event"]
    event.map_url = MAP
    event.save()
    url = reverse("events:detail", args=[event.slug])
    member = login(world["member"])
    assert MAP not in member.get(url).content.decode()
    services.register(event, world["member"])
    page = member.get(url).content.decode()
    assert MAP in page and "মানচিত্রে দেখুন" in page
    ticket = member.get(reverse("events:ticket", args=[event.slug])).content.decode()
    assert MAP in ticket


def test_map_link_never_goes_to_the_wiki(world):
    event = world["dhaka_event"]
    event.map_url = MAP
    event.save()
    assert "goo.gl" not in builder.build_new_page(event)


def test_change_request_can_carry_a_new_map_link(world, login):
    event = world["dhaka_event"]
    event.host = world["member"]
    event.save()
    member = login(world["member"])
    member.post(reverse("events:change_request", args=[event.slug]), {"map_url": "https://maps.app.goo.gl/New1", "comment": "জায়গা বদল"})
    cr = ChangeRequest.objects.get(event=event)
    assert cr.changes == {"map_url": "https://maps.app.goo.gl/New1"}
    coord = login(world["coord"])
    coord.post(reverse("events:change_request_decide", args=[event.slug, cr.pk]), {"decision": "approve"})
    event.refresh_from_db()
    assert event.map_url == "https://maps.app.goo.gl/New1"


def test_edit_form_keeps_the_date_and_times(world, login):
    """Browsers only understand YYYY-MM-DD and HH:MM in date and time boxes."""
    client = login(world["coord"])
    html = client.get(reverse("events:edit", args=[world["dhaka_event"].slug])).content.decode()
    start = world["dhaka_event"].start_at
    from django.utils import timezone

    local = timezone.localtime(start)
    assert f'name="date" value="{local:%Y-%m-%d}"' in html
    assert f'name="start_time" value="{local:%H:%M}"' in html


def test_edit_without_time_change_does_not_ask_to_notify(world, login):
    from datetime import timedelta

    from django.utils import timezone as tz

    event = world["dhaka_event"]
    # A fixed afternoon slot, so the test does not depend on the time of day it runs.
    event.start_at = tz.localtime(event.start_at).replace(hour=15, minute=0, second=0, microsecond=0)
    event.end_at = event.start_at + timedelta(hours=3)
    event.save()
    services.register(event, world["member"])
    from django.utils import timezone

    local = timezone.localtime(event.start_at)
    end = timezone.localtime(event.end_at)
    client = login(world["coord"])
    data = _edit_data(event, date=f"{local:%Y-%m-%d}", start_time=f"{local:%H:%M}", end_time=f"{end:%H:%M}", map_url=MAP)
    resp = client.post(reverse("events:edit", args=[event.slug]), data)
    assert resp.status_code == 302, resp.context["form"].errors if resp.context else ""
    assert "/notify/" not in resp["Location"]
