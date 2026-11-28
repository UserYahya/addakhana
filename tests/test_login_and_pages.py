import httpx
from django.test import RequestFactory
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.views import _finish_login
from apps.communities.models import Ban

META = "https://meta.wikimedia.org/w/api.php"


def _request():
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.contrib.sessions.backends.db import SessionStore

    request = RequestFactory().get("/accounts/oauth/callback/")
    request.session = SessionStore()
    request._messages = FallbackStorage(request)
    return request


def test_login_creates_user_by_central_id(site, respx_mock):
    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 4242, "name": "New Person", "home": "bnwiki", "registration": "2020-01-01T00:00:00Z", "editcount": 900}}})
    resp = _finish_login(_request(), {"sub": "4242", "username": "New Person", "email": "np@example.org", "confirmed_email": True}, "/")
    assert resp.status_code == 302
    user = User.objects.get(central_id=4242)
    assert user.wiki_email == "np@example.org" and user.global_editcount == 900


def test_renamed_user_keeps_account(site, respx_mock):
    User.objects.create(username="Old Name", central_id=77)
    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 77, "name": "New Name"}}})
    _finish_login(_request(), {"sub": "77", "username": "New Name"}, "/")
    assert User.objects.get(central_id=77).username == "New Name"


def test_locked_and_banned_accounts_refused(site, respx_mock):
    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 5, "name": "Locked", "locked": True}}})
    assert _finish_login(_request(), {"sub": "5", "username": "Locked"}, "/").status_code == 403
    banned = User.objects.create(username="Banned", central_id=6)
    Ban.objects.create(user=banned, reason="x")
    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 6, "name": "Banned"}}})
    assert _finish_login(_request(), {"sub": "6", "username": "Banned"}, "/").status_code == 403


def test_onboarding_required_before_anything_else(world, login):
    world["member"].agreements_version = 0
    world["member"].save()
    resp = login(world["member"]).get("/")
    assert resp.status_code == 302 and "/accounts/onboarding/" in resp["Location"]


def test_pages_render(world, login, respx_mock):
    """Smoke test: every main page renders for the people who may see it."""
    e = world["dhaka_event"]
    pages = {
        world["member"]: ["/", reverse("communities:list"), reverse("communities:detail", args=["dhaka"]), reverse("events:detail", args=[e.slug]),
                          reverse("events:register", args=[e.slug]), reverse("events:history"), reverse("accounts:profile"), reverse("core:privacy"),
                          reverse("core:conduct"), reverse("core:report") + f"?event={e.slug}", reverse("events:propose")],
        world["coord"]: ["/", reverse("events:manage"), reverse("events:create"), reverse("events:edit", args=[e.slug]), reverse("events:registrations", args=[e.slug]),
                         reverse("events:checkin", args=[e.slug]), reverse("events:photo_list", args=[e.slug]), reverse("events:message", args=[e.slug]),
                         reverse("events:cancel", args=[e.slug]), reverse("communities:detail", args=["dhaka"]), reverse("communities:members_add", args=["dhaka"]),
                         reverse("communities:roles", args=["dhaka"])],
        world["admin"]: [reverse("manage:health"), reverse("manage:settings"), reverse("manage:logs"), reverse("manage:audit"), reverse("manage:notifications"),
                         reverse("manage:users"), reverse("manage:concerns"), reverse("communities:create")],
        world["visitor"]: ["/", reverse("communities:detail", args=["dhaka"])],
    }
    for user, urls in pages.items():
        client = login(user)
        for url in urls:
            resp = client.get(url)
            assert resp.status_code == 200, f"{user} {url} → {resp.status_code}"


def test_csv_export_and_audit(world, login):
    from apps.core.models import AuditLog
    from apps.events.services import register

    register(world["dhaka_event"], world["member"])
    resp = login(world["coord"]).get(reverse("events:registrations_csv", args=[world["dhaka_event"].slug]))
    assert resp.status_code == 200 and "Member Dhaka" in resp.content.decode("utf-8-sig")
    assert AuditLog.objects.filter(action="registrations.export").exists()


def test_account_deletion_anonymises(world, login):
    client = login(world["member"])
    client.post(reverse("accounts:delete"), {"confirm": "Member Dhaka"})
    user = User.objects.get(pk=world["member"].pk)
    assert not user.is_active and user.phone == "" and user.central_id is None


def test_tick_runs_periodic_tasks(world, django_capture_on_commit_callbacks):
    from datetime import timedelta

    from django.utils import timezone

    from apps.core.tasks import tick
    from apps.events.models import Event

    e = world["dhaka_event"]
    e.start_at = timezone.now() - timedelta(hours=4)
    e.end_at = timezone.now() - timedelta(hours=1)
    e.save()
    with django_capture_on_commit_callbacks(execute=True):
        result = tick()
    assert result["conclude"] >= 1
    assert Event.objects.get(pk=e.pk).status == "concluded"


def test_login_without_email_grant_is_flagged(site, respx_mock):
    from apps.core.models import Heartbeat, TechLog

    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 91, "name": "No Grant"}}})
    _finish_login(_request(), {"sub": "91", "username": "No Grant"}, "/")
    assert Heartbeat.objects.get(name="login_email").info == {"granted": False}
    assert TechLog.objects.filter(message__contains="no email grant").count() == 1
    # A second login does not log the same warning again.
    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 91, "name": "No Grant"}}})
    _finish_login(_request(), {"sub": "91", "username": "No Grant"}, "/")
    assert TechLog.objects.filter(message__contains="no email grant").count() == 1


def test_login_with_unconfirmed_email_warns_member(site, respx_mock):
    from django.contrib.messages import get_messages

    from apps.core.models import Heartbeat

    respx_mock.get(META).respond(200, json={"query": {"globaluserinfo": {"id": 92, "name": "No Mail"}}})
    request = _request()
    _finish_login(request, {"sub": "92", "username": "No Mail", "email": "", "confirmed_email": False}, "/")
    assert Heartbeat.objects.get(name="login_email").info == {"granted": True}
    assert User.objects.get(central_id=92).wiki_email == ""
    assert any("Special:Preferences" in str(m) for m in get_messages(request))
