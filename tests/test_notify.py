from datetime import time

import httpx
import pytest
from django.core import mail

from apps.notify.models import Delivery, Notification, SmsUsage
from apps.notify.providers import BrevoEmail, MimSms
from apps.notify.services import deliver, in_quiet_hours, notify


def test_announcement_goes_to_members_with_personal_links(world, django_capture_on_commit_callbacks):
    world["dhaka_event"].co_organisers.clear()
    with django_capture_on_commit_callbacks(execute=True):
        n = notify("announce", "members", event=world["dhaka_event"], email=True, sms=False, personal_links=True)
    n.refresh_from_db()
    recipients = sorted(m.to[0] for m in mail.outbox)
    assert recipients == ["coorddhaka@example.org", "memberdhaka@example.org"]
    assert all("/i/" in m.body for m in mail.outbox)
    assert "গোপন ভেন্যু" not in mail.outbox[0].body
    assert n.status == "done"


def test_promotional_sms_waits_for_morning(world, site, django_capture_on_commit_callbacks):
    site.sms_quiet_start, site.sms_quiet_end = time(0, 0), time(23, 59)
    site.save()
    with django_capture_on_commit_callbacks(execute=True):
        n = notify("announce", "members", event=world["dhaka_event"], email=False, sms=True)
    n.refresh_from_db()
    assert n.status == Notification.Status.DEFERRED
    assert not Delivery.objects.filter(notification=n).exists()


def test_transactional_sms_ignores_quiet_hours(world, site, django_capture_on_commit_callbacks):
    site.sms_quiet_start, site.sms_quiet_end = time(0, 0), time(23, 59)
    site.save()
    from apps.events.services import register

    with django_capture_on_commit_callbacks(execute=True):
        register(world["dhaka_event"], world["member"])
    assert Delivery.objects.filter(channel="sms", status="sent").count() == 1
    assert SmsUsage.objects.get(community=world["dhaka"]).segments >= 1


def test_quota_blocks_announcements(world, site, django_capture_on_commit_callbacks):
    site.sms_quiet_start = site.sms_quiet_end = time(0, 0)
    site.save()
    world["dhaka"].sms_monthly_quota = 1
    world["dhaka"].save()
    for user in (world["coord"], world["member"]):
        user.notify_new_sms = True
        user.save()
    with django_capture_on_commit_callbacks(execute=True):
        notify("announce", "members", event=world["dhaka_event"], email=False, sms=True)
    assert set(Delivery.objects.filter(channel="sms").values_list("status", flat=True)) == {"blocked"}


def test_quiet_hours_across_midnight(site):
    from datetime import datetime

    from django.utils import timezone

    tz = timezone.get_current_timezone()
    assert in_quiet_hours(site, datetime(2026, 12, 12, 22, 0, tzinfo=tz))
    assert in_quiet_hours(site, datetime(2026, 12, 12, 8, 59, tzinfo=tz))
    assert not in_quiet_hours(site, datetime(2026, 12, 12, 9, 0, tzinfo=tz))


def test_mim_success_and_http200_error(site, respx_mock):
    site.mim_api_key = "KEY"
    site.mim_username = "me@example.org"
    site.mim_sender_id = "8809600000000"
    route = respx_mock.post("https://api.mimsms.com/api/V2/SMS")
    route.respond(200, json={"statusCode": "200", "status": "Success", "trxnId": "T1", "success_Data": [{"mobNumber": "8801712345678", "trackingId": "TRK1", "sms_Count": 2, "lang_Type": "Unicode"}]})
    result = MimSms(site).send_one("8801712345678", "বাংলা বার্তা", True)
    assert result.ok and result.provider_id == "TRK1" and result.segments == 2
    sent = route.calls.last.request
    assert b'"transactionType":"T"' in sent.content.replace(b" ", b"")
    route.respond(200, json={"statusCode": "401", "status": "Unauthorized", "responseResult": "Invalid UserName & Password", "error_Data": [{"errorParm": "User x ApiKey:KEY"}]})
    result = MimSms(site).send_one("8801712345678", "x", True)
    assert not result.ok


def test_mim_dsms_batches(site, respx_mock):
    site.mim_api_key = "KEY"
    route = respx_mock.post("https://api.mimsms.com/api/V2/DSMS")
    route.respond(200, json={"statusCode": "200", "success_Data": [[{"mobNumber": "8801711111111", "trackingId": "A", "sms_Count": 1}]]})
    results = MimSms(site).send_many([("8801711111111", "a"), ("8801722222222", "b")], False)
    assert results[0].ok and results[0].provider_id == "A"
    assert not results[1].ok


def test_brevo_email(site, respx_mock):
    site.brevo_api_key = "xkeysib-test"
    site.email_from_address = "events@example.org"
    route = respx_mock.post("https://api.brevo.com/v3/smtp/email").respond(201, json={"messageId": "<abc@brevo>"})
    result = BrevoEmail(site).send("a@example.org", "বিষয়", "লেখা", "<p>লেখা</p>", [("x.ics", b"BEGIN", "text/calendar")])
    assert result.ok and result.provider_id == "<abc@brevo>"
    assert route.calls.last.request.headers["api-key"] == "xkeysib-test"


def test_brevo_failure_falls_back_to_toolforge_for_transactional(site, respx_mock, settings):
    from apps.notify.providers import send_email

    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    site.email_provider = "brevo"
    site.brevo_api_key = "k"
    site.email_from_address = "events@example.org"
    respx_mock.post("https://api.brevo.com/v3/smtp/email").respond(500)
    from unittest import mock

    with mock.patch("apps.notify.providers.ToolforgeEmail.connection", lambda self: __import__("django.core.mail", fromlist=["get_connection"]).get_connection()):
        result, provider = send_email(site, "a@example.org", "s", "t", transactional=True)
    assert result.ok and provider == "toolforge"
