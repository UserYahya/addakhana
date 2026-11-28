import json

import pytest
from django.template import Context, Template
from django.urls import reverse

from apps.accounts.commons import COMMONS_API, crop_box, file_title
from apps.accounts.models import User

THUMB = "https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2c/My_photo.jpg/330px-My_photo.jpg"


@pytest.fixture(autouse=True)
def _fresh_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _commons(respx_mock, title="My photo.jpg", mime="image/jpeg", width=600, height=900, missing=False):
    page = {"title": f"File:{title}"}
    if missing:
        page["missing"] = True
    else:
        page["imageinfo"] = [{"thumburl": THUMB + "?utm_source=commons.wikimedia.org", "url": "https://upload.wikimedia.org/x", "width": width, "height": height, "mime": mime}]
    return respx_mock.get(COMMONS_API).respond(200, json={"query": {"pages": [page]}})


@pytest.mark.parametrize(
    "value, expected",
    [
        ("https://commons.wikimedia.org/wiki/File:My_photo.jpg", "My photo.jpg"),
        ("https://commons.m.wikimedia.org/wiki/File:My%20photo.jpg?uselang=bn", "My photo.jpg"),
        ("https://commons.wikimedia.org/w/index.php?title=File:My_photo.jpg&oldid=1", "My photo.jpg"),
        ("https://bn.wikipedia.org/wiki/Foo#/media/File:My_photo.jpg", "My photo.jpg"),
        ("https://upload.wikimedia.org/wikipedia/commons/2/2c/My_photo.jpg", "My photo.jpg"),
        (THUMB, "My photo.jpg"),
        ("File:my photo.jpg", "My photo.jpg"),
        ("চিত্র:আমার ছবি.jpg", "আমার ছবি.jpg"),
        ("my_photo.jpg", "My photo.jpg"),
    ],
)
def test_reads_commons_links(value, expected):
    assert file_title(value) == expected


@pytest.mark.parametrize("value", ["", "https://example.org/wiki/File:x.jpg", "https://commons.wikimedia.org/wiki/Main_Page", "no extension", "File:a/b.jpg"])
def test_rejects_other_links(value):
    assert file_title(value) is None


def test_crop_box_centres_the_chosen_point_and_stays_inside():
    # A portrait photo (2:3) zoomed 2x, centred on the face at 50% / 30%.
    c = crop_box(2 / 3, 50, 30, 200)
    assert c["width"] == pytest.approx(200) and c["height"] == pytest.approx(300)
    assert c["left"] == pytest.approx(-50) and c["top"] == pytest.approx(-40)
    # A point at the very edge never leaves an empty gap.
    edge = crop_box(2 / 3, 0, 0, 100)
    assert edge["left"] == 0 and edge["top"] == 0


def test_save_photo_with_crop(world, login, respx_mock):
    _commons(respx_mock)
    client = login(world["member"])
    resp = client.post(reverse("accounts:avatar"), {"source": "https://commons.wikimedia.org/wiki/File:My_photo.jpg", "x": "50", "y": "30", "zoom": "180"})
    assert resp.status_code == 302
    user = User.objects.get(pk=world["member"].pk)
    assert (user.avatar_file, user.avatar_url, user.avatar_x, user.avatar_y, user.avatar_zoom) == ("My photo.jpg", THUMB, 50, 30, 180)
    assert user.avatar_ratio == pytest.approx(0.6667, abs=1e-3)
    # Re-cropping the same photo needs no new lookup.
    respx_mock.reset()
    resp = client.post(reverse("accounts:avatar"), {"source": "File:My photo.jpg", "x": "40", "y": "20", "zoom": "220"})
    assert resp.status_code == 302
    user.refresh_from_db()
    assert (user.avatar_x, user.avatar_y, user.avatar_zoom) == (40, 20, 220)


@pytest.mark.parametrize(
    "kwargs, message",
    [({"missing": True}, "কোনো ছবি পাওয়া গেল না"), ({"mime": "application/pdf"}, "ছবির ফাইল নয়")],
)
def test_bad_photo_is_refused(world, login, respx_mock, kwargs, message):
    _commons(respx_mock, **kwargs)
    client = login(world["member"])
    resp = client.post(reverse("accounts:avatar"), {"source": "File:My photo.jpg", "x": "50", "y": "50", "zoom": "100"})
    assert resp.status_code == 400
    assert message in resp.content.decode()
    assert User.objects.get(pk=world["member"].pk).avatar_file == ""


def test_preview_endpoint(world, login, respx_mock):
    _commons(respx_mock)
    client = login(world["member"])
    data = json.loads(client.get(reverse("accounts:avatar_preview"), {"source": "File:My_photo.jpg"}).content)
    assert data["ok"] and data["thumb"] == THUMB and data["page"].endswith("File:My_photo.jpg")
    bad = json.loads(client.get(reverse("accounts:avatar_preview"), {"source": "https://example.org/x.jpg"}).content)
    assert bad["ok"] is False


def test_remove_photo(world, login):
    user = world["member"]
    user.avatar_file, user.avatar_url = "My photo.jpg", THUMB
    user.save()
    client = login(user)
    client.post(reverse("accounts:avatar"), {"remove": "1"})
    user.refresh_from_db()
    assert user.avatar_file == "" and user.avatar_url == ""


def test_avatar_shows_photo_or_initials(world):
    user = world["member"]
    tpl = Template("{% avatar user %}")
    assert "ak-avatar--photo" not in tpl.render(Context({"user": user}))
    user.avatar_file, user.avatar_url, user.avatar_ratio, user.avatar_zoom = "My photo.jpg", THUMB, 0.6667, 150
    html = tpl.render(Context({"user": user}))
    assert "ak-avatar--photo" in html and THUMB in html and 'loading="lazy"' in html


def test_coordinator_sees_member_photo_in_lists(world, login):
    member = world["member"]
    member.avatar_file, member.avatar_url = "My photo.jpg", THUMB
    member.save()
    client = login(world["coord"])
    page = client.get(reverse("communities:detail", args=[world["dhaka"].slug])).content.decode()
    assert THUMB in page


def test_deleting_account_removes_photo(world, login):
    user = world["member"]
    user.avatar_file, user.avatar_url = "My photo.jpg", THUMB
    user.save()
    client = login(user)
    client.post(reverse("accounts:delete"), {"confirm": user.username})
    user.refresh_from_db()
    assert user.avatar_file == "" and user.avatar_url == ""
