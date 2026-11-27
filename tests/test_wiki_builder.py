from pathlib import Path

import pytest

from apps.events.models import NoteRevision, Registration
from apps.wikisync import builder
from tests.conftest import make_event, make_user

# An anonymised copy of a real bd.wikimedia.org meetup page (structure and spacing kept as-is).
EXAMPLE = (Path(__file__).resolve().parent / "fixtures" / "example-event-page.wikitext").read_text(encoding="utf-8")


def test_finds_participants_on_real_page(db, site):
    names = builder.find_participant_usernames(EXAMPLE)
    assert len(names) == 9
    assert "Guest Four" in names and "Guest Six" in names and "Guest Eight" in names


def test_new_page_hides_day_time_venue_and_people(world):
    event = world["dhaka_event"]
    event.contacts.add(world["coord"])
    text = builder.build_new_page(event)
    assert "{{তথ্যছক কার্যক্রম" in text
    assert "গোপন ভেন্যু" not in text and "মিরপুর-১" not in text and "বাড়ি ১" not in text
    assert "নিবন্ধিত সদস্যদের জানানো হবে" in text
    assert "শুরুর ঘণ্টা" not in text
    # The day parameter must be present but empty, or the template renders "১".
    assert "| দিন" in text and [l for l in text.splitlines() if l.startswith("| দিন")][0].split("=", 1)[1].strip() == ""
    assert builder.P_START in text and builder.PRIVATE_NOTICE in text
    assert "[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]" in text
    assert "[[User:Coord Dhaka|Coord Dhaka]]" in text


def test_completing_the_real_example_page(world):
    event = world["dhaka_event"]
    event.commons_category = "Dhaka meetup photos"
    event.save()
    a = make_user("Alice", display_name="অ্যালিস")
    b = make_user("Bob")
    Registration.objects.create(event=event, user=a, status="confirmed", attended=True)
    Registration.objects.create(event=event, user=b, status="confirmed", attended=True, publish_name=False)
    NoteRevision.objects.create(event=event, author=a, body="প্রথম সিদ্ধান্ত\n* দ্বিতীয় সিদ্ধান্ত")
    out = builder.apply_post_event(EXAMPLE, event)
    assert "| ভেন্যু           = গোপন ভেন্যু" in out  # alignment preserved
    assert "শুরুর ঘণ্টা" in out
    assert "[[বিষয়শ্রেণী:আসন্ন/চলমান কার্যক্রম]]" not in out
    assert "{{অংশগ্রহণকারী|নাম=অ্যালিস|ব্যবহারকারী=Alice}}" in out
    assert "ব্যবহারকারী=Bob" not in out  # opted out
    assert "== সভার নোট ==" in out and "* প্রথম সিদ্ধান্ত" in out and "* দ্বিতীয় সিদ্ধান্ত" in out
    assert "{{কমন্স বিষয়শ্রেণী|Dhaka meetup photos}}" in out
    # Hand-written content elsewhere on the page survives
    assert "উইকিস্কলার নিয়ে আলোচনা" in out
    assert "ফেসবুক ইভেন্ট পাতার আইডি" in out


def test_completing_our_own_page_uses_managed_regions(world):
    event = world["dhaka_event"]
    a = make_user("Alice")
    Registration.objects.create(event=event, user=a, status="confirmed", attended=True)
    page = builder.build_new_page(event) + "\n== হাতে লেখা অংশ ==\nএটি থাকবে।\n"
    out = builder.apply_post_event(page, event)
    assert builder.PRIVATE_NOTICE not in out
    assert out.count(builder.P_START) == 1
    assert "এটি থাকবে।" in out
    # Running it twice changes nothing more
    assert builder.apply_post_event(out, event) == out


def test_manual_signups_detected(world):
    page = builder.build_new_page(world["dhaka_event"]) + "\n# {{অংশগ্রহণকারী|নাম=কেউ|ব্যবহারকারী=Stranger}}\n"
    assert builder.manual_signups(page) == ["Stranger"]
