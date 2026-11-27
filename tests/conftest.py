from datetime import timedelta

import pytest
import respx
from django.utils import timezone

from apps.accounts.models import User
from apps.communities.models import Community, CommunityRole, Membership
from apps.core.models import SiteSettings
from apps.events.models import Event


@pytest.fixture(autouse=True)
def respx_mock():
    """No real network in tests: any HTTP call a test did not mock fails loudly."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as mock:
        yield mock


@pytest.fixture
def site(db):
    s = SiteSettings.get()
    s.feature_phone = True
    s.feature_photo_consent = True
    s.feature_questions = True
    s.feature_display_name = True
    s.sms_provider = SiteSettings.SmsProvider.CONSOLE
    s.save()
    return s


def make_user(username, **extra):
    user = User.objects.create(username=username, wiki_email=extra.pop("email", f"{username.lower().replace(' ', '')}@example.org"), **extra)
    user.agreements_version = SiteSettings.get().agreements_version
    user.save()
    return user


def make_community(slug, name=None):
    return Community.objects.create(name=name or f"{slug} উইকিমিডিয়া সম্প্রদায়", short_name=slug, slug=slug, district="ঢাকা", division="ঢাকা")


def make_event(community, days=10, **extra):
    start = (timezone.now() + timedelta(days=days)).replace(microsecond=0)
    defaults = {
        "title": f"{community.short_name} মিটআপ",
        "start_at": start,
        "end_at": start + timedelta(hours=3),
        "venue_name": "গোপন ভেন্যু",
        "area": "মিরপুর-১",
        "address": "বাড়ি ১, রোড ২",
        "district": "ঢাকা",
        "division": "ঢাকা",
        "status": Event.Status.PUBLISHED,
    }
    defaults.update(extra)
    return Event.objects.create(community=community, **defaults)


@pytest.fixture
def world(site):
    """Two communities, each with a chief coordinator and a member, plus a visitor and a super admin."""
    dhaka = make_community("dhaka", "ঢাকা উইকিমিডিয়া সম্প্রদায়")
    ctg = make_community("ctg", "চট্টগ্রাম উইকিমিডিয়া সম্প্রদায়")
    coord = make_user("Coord Dhaka", phone="8801711111111")
    member = make_user("Member Dhaka", phone="8801722222222", photo_consent="no")
    coord_ctg = make_user("Coord Ctg")
    member_ctg = make_user("Member Ctg")
    visitor = make_user("Visitor")
    admin = make_user("Admin", is_superuser=True, is_staff=True)
    CommunityRole.objects.create(community=dhaka, user=coord, role="chief")
    CommunityRole.objects.create(community=ctg, user=coord_ctg, role="chief")
    Membership.objects.create(community=dhaka, user=member)
    Membership.objects.create(community=ctg, user=member_ctg)
    return {
        "dhaka": dhaka,
        "ctg": ctg,
        "coord": coord,
        "member": member,
        "coord_ctg": coord_ctg,
        "member_ctg": member_ctg,
        "visitor": visitor,
        "admin": admin,
        "dhaka_event": make_event(dhaka),
        "ctg_event": make_event(ctg),
    }


@pytest.fixture
def login(client):
    def _login(user):
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        client.force_login(user)
        return client

    return _login
