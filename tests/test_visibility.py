import pytest
from django.urls import reverse

from apps.events.links import invite_token
from apps.events.models import Event

EVENT_URLS = ["events:detail", "events:register", "events:ticket", "events:ics", "events:registrations", "events:checkin", "events:edit", "wikisync:review"]


@pytest.mark.parametrize("name", EVENT_URLS)
def test_member_of_dhaka_never_sees_ctg_event(world, login, name):
    client = login(world["member"])
    resp = client.get(reverse(name, args=[world["ctg_event"].slug]))
    assert resp.status_code == 404


@pytest.mark.parametrize("name", EVENT_URLS)
def test_visitor_sees_nothing(world, login, name):
    client = login(world["visitor"])
    assert client.get(reverse(name, args=[world["dhaka_event"].slug])).status_code == 404


def test_anonymous_redirected_to_login(world, client):
    resp = client.get(reverse("events:detail", args=[world["dhaka_event"].slug]))
    assert resp.status_code == 302 and "/accounts/login/" in resp["Location"]


def test_member_sees_own_community_event_without_venue(world, login):
    client = login(world["member"])
    resp = client.get(reverse("events:detail", args=[world["dhaka_event"].slug]))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert world["dhaka_event"].title in body
    assert "গোপন ভেন্যু" not in body and "বাড়ি ১" not in body
    assert "নিবন্ধন করলে দেখতে পাবেন" in body


def test_drafts_are_hidden_from_members(world, login):
    event = world["dhaka_event"]
    event.status = Event.Status.DRAFT
    event.save()
    assert login(world["member"]).get(reverse("events:detail", args=[event.slug])).status_code == 404
    assert login(world["coord"]).get(reverse("events:detail", args=[event.slug])).status_code == 200


def test_co_organiser_members_can_see(world, login):
    world["dhaka_event"].co_organisers.add(world["ctg"])
    assert login(world["member_ctg"]).get(reverse("events:detail", args=[world["dhaka_event"].slug])).status_code == 200


def test_invite_link_for_other_community_is_404(world, client):
    token = invite_token(world["ctg_event"], world["member"])
    assert client.get(reverse("events:invite", args=[token])).status_code == 404


def test_tampered_invite_link_is_404(world, client):
    token = invite_token(world["dhaka_event"], world["member"])
    assert client.get(reverse("events:invite", args=[token[:-2] + "xx"])).status_code == 404


def test_coordinator_of_other_community_cannot_manage(world, login):
    client = login(world["coord_ctg"])
    assert client.get(reverse("events:edit", args=[world["dhaka_event"].slug])).status_code == 404
    assert client.get(reverse("communities:members_add", args=["dhaka"])).status_code == 403


def test_members_cannot_open_manage_pages(world, login):
    client = login(world["member"])
    assert client.get(reverse("events:manage")).status_code == 403
    assert client.get(reverse("events:create")).status_code == 403
    assert client.get(reverse("manage:settings")).status_code == 403


def test_superadmin_sees_everything(world, login):
    client = login(world["admin"])
    assert client.get(reverse("events:detail", args=[world["ctg_event"].slug])).status_code == 200
    assert client.get(reverse("manage:settings")).status_code == 200
