from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from apps.events.models import Event, Registration
from apps.wikisync.models import WikiEdit
from apps.wikisync.views import SESSION_KEY

API = "https://bd.wikimedia.org/w/api.php"


def _missing_page(request):
    import httpx

    params = dict(request.url.params) if request.method == "GET" else {}
    if params.get("meta") == "tokens":
        return httpx.Response(200, json={"query": {"tokens": {"csrftoken": "abc123+\\"}}})
    return httpx.Response(200, json={"curtimestamp": "2026-11-27T10:00:00Z", "query": {"pages": [{"title": "কার্যক্রম:x", "missing": True}]}})


def _connect(client):
    session = client.session
    session[SESSION_KEY] = {"access_token": "AT", "expires_at": (timezone.now() + timedelta(hours=1)).isoformat()}
    session.save()


def test_review_shows_diff_and_requires_connection(world, login, respx_mock):
    respx_mock.get(API).mock(side_effect=_missing_page)
    client = login(world["coord"])
    resp = client.get(reverse("wikisync:review", args=[world["dhaka_event"].slug]))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "নিবন্ধিত সদস্যদের জানানো হবে" in body
    assert "গোপন ভেন্যু" not in body
    assert "উইকি অ্যাকাউন্ট যুক্ত করুন" in body


def test_publish_creates_page_from_own_account(world, login, respx_mock):
    respx_mock.get(API).mock(side_effect=_missing_page)
    edit = respx_mock.post(API).respond(200, json={"edit": {"result": "Success", "newrevid": 555}})
    client = login(world["coord"])
    _connect(client)
    review = client.get(reverse("wikisync:review", args=[world["dhaka_event"].slug]))
    ctx = review.context
    resp = client.post(
        reverse("wikisync:review", args=[world["dhaka_event"].slug]),
        {"action": "publish", "kind": "create", "fingerprint": ctx["fingerprint"], "base_revid": "", "reviewed": "1", "summary": "test", "title": ctx["title"]},
    )
    assert resp.status_code == 302
    request = edit.calls.last.request
    body = request.content.decode()
    assert "assertuser=Coord+Dhaka" in body and "createonly=1" in body
    assert request.headers["Authorization"] == "Bearer AT"
    event = Event.objects.get(pk=world["dhaka_event"].pk)
    assert event.wiki_created and event.wiki_last_revid == 555
    assert WikiEdit.objects.get().published_by == world["coord"]


def test_publish_without_review_checkbox_is_refused(world, login, respx_mock):
    respx_mock.get(API).mock(side_effect=_missing_page)
    edit = respx_mock.post(API).respond(200, json={"edit": {"result": "Success", "newrevid": 1}})
    client = login(world["coord"])
    _connect(client)
    ctx = client.get(reverse("wikisync:review", args=[world["dhaka_event"].slug])).context
    client.post(reverse("wikisync:review", args=[world["dhaka_event"].slug]), {"action": "publish", "kind": "create", "fingerprint": ctx["fingerprint"], "base_revid": ""})
    assert not edit.called


def test_changed_page_requires_new_review(world, login, respx_mock):
    import httpx

    event = world["dhaka_event"]
    event.wiki_created = True
    event.wiki_title = "কার্যক্রম:x"
    event.status = Event.Status.CONCLUDED
    event.end_at = timezone.now() - timedelta(hours=1)
    event.start_at = event.end_at - timedelta(hours=3)
    event.save()
    Registration.objects.create(event=event, user=world["member"], status="confirmed", attended=True)
    page_json = {"curtimestamp": "t", "query": {"pages": [{"title": "কার্যক্রম:x", "revisions": [{"revid": 20, "timestamp": "t", "slots": {"main": {"content": "{{তথ্যছক কার্যক্রম\n| দিন =\n}}\n[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]"}}}]}]}}

    def responder(request):
        if request.url.params.get("meta") == "tokens":
            return httpx.Response(200, json={"query": {"tokens": {"csrftoken": "abc+\\"}}})
        return httpx.Response(200, json=page_json)

    respx_mock.get(API).mock(side_effect=responder)
    edit = respx_mock.post(API).respond(200, json={"edit": {"result": "Success", "newrevid": 21}})
    client = login(world["coord"])
    _connect(client)
    ctx = client.get(reverse("wikisync:review", args=[event.slug])).context
    assert ctx["kind"] == "complete"
    # Someone else edited the page in the meantime: the posted base revision no longer matches.
    client.post(reverse("wikisync:review", args=[event.slug]), {"action": "publish", "kind": "complete", "fingerprint": ctx["fingerprint"], "base_revid": "19", "reviewed": "1"})
    assert not edit.called
    client.post(reverse("wikisync:review", args=[event.slug]), {"action": "publish", "kind": "complete", "fingerprint": ctx["fingerprint"], "base_revid": "20", "reviewed": "1"})
    assert edit.called
    event.refresh_from_db()
    assert event.status == "finalised" and event.wiki_completed_at


def test_member_cannot_publish_completion(world, login, respx_mock):
    event = world["dhaka_event"]
    event.wiki_created = True
    event.status = Event.Status.CONCLUDED
    event.save()
    client = login(world["member"])
    assert client.get(reverse("wikisync:review", args=[event.slug]) + "?kind=complete").status_code == 403


def _start_connect(client, next_url):
    from urllib.parse import parse_qs, urlparse

    resp = client.get(reverse("wikisync:connect"), {"next": next_url})
    assert resp.status_code == 302
    query = parse_qs(urlparse(resp["Location"]).query)
    assert query["client_id"] == ["publish-id"]
    return query["state"][0]


def test_edit_permission_login_keeps_site_login(world, login, respx_mock, settings):
    settings.OAUTH_PUBLISH_CLIENT_ID, settings.OAUTH_PUBLISH_CLIENT_SECRET = "publish-id", "publish-secret"
    coord = world["coord"]
    client = login(coord)
    session_before = client.session.session_key
    next_url = reverse("wikisync:review", args=[world["dhaka_event"].slug]) + "?kind=notes"
    state = _start_connect(client, next_url)
    respx_mock.post("https://bd.wikimedia.org/w/rest.php/oauth2/access_token").respond(200, json={"access_token": "AT2", "expires_in": 14400})
    respx_mock.get(API).respond(200, json={"query": {"userinfo": {"id": 1, "name": coord.username}}})
    resp = client.get(reverse("wikisync:callback"), {"state": state, "code": "abc"})
    assert resp.status_code == 302 and resp["Location"] == next_url
    session = client.session
    assert session.session_key == session_before
    assert session["_auth_user_id"] == str(coord.pk)
    assert session[SESSION_KEY]["access_token"] == "AT2"


def test_edit_permission_for_another_wiki_account_is_refused(world, login, respx_mock, settings):
    settings.OAUTH_PUBLISH_CLIENT_ID, settings.OAUTH_PUBLISH_CLIENT_SECRET = "publish-id", "publish-secret"
    coord = world["coord"]
    client = login(coord)
    state = _start_connect(client, "/")
    respx_mock.post("https://bd.wikimedia.org/w/rest.php/oauth2/access_token").respond(200, json={"access_token": "AT3", "expires_in": 14400})
    respx_mock.get(API).respond(200, json={"query": {"userinfo": {"id": 2, "name": "Someone Else"}}})
    client.get(reverse("wikisync:callback"), {"state": state, "code": "abc"})
    session = client.session
    assert session["_auth_user_id"] == str(coord.pk)
    assert SESSION_KEY not in session


def test_expired_edit_token_returns_to_same_review(world, login, respx_mock, settings):
    settings.OAUTH_PUBLISH_CLIENT_ID = "publish-id"
    respx_mock.get(API).mock(side_effect=_missing_page)
    client = login(world["coord"])
    url = reverse("wikisync:review", args=[world["dhaka_event"].slug])
    resp = client.post(url, {"action": "publish", "kind": "create", "reviewed": "1"})
    assert resp.status_code == 302
    assert resp["Location"].startswith(reverse("wikisync:connect"))
    assert "kind%3Dcreate" in resp["Location"]
