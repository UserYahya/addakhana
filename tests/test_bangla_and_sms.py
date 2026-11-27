from datetime import date, datetime

import pytest
from django.utils import timezone

from apps.core import bangla
from apps.core.logging import redact
from apps.notify.sms import InvalidPhone, mask_phone, normalize_bd_phone, segment_info


def test_bangabda_revised_calendar():
    assert bangla.bangabda(date(2026, 12, 12)) == (1433, 8, 27)  # ২৭ অগ্রহায়ণ ১৪৩৩
    assert bangla.bangabda(date(2026, 4, 14)) == (1433, 1, 1)  # পহেলা বৈশাখ
    assert bangla.bangabda(date(2026, 4, 13)) == (1432, 12, 30)
    assert bangla.bangabda(date(2026, 12, 16)) == (1433, 9, 1)  # ১ পৌষ


def test_bangla_formatting():
    tz = timezone.get_current_timezone()
    dt = datetime(2026, 12, 12, 15, 0, tzinfo=tz)
    assert bangla.bn_date(dt) == "শনিবার, ১২ ডিসেম্বর ২০২৬"
    assert bangla.bn_time(dt) == "বিকাল ৩টা"
    assert bangla.bn_time(dt.replace(hour=18, minute=30)) == "সন্ধ্যা ৬:৩০"
    assert bangla.bn_number(1240) == "১,২৪০"
    assert bangla.bn_number(1234567) == "১২,৩৪,৫৬৭"


@pytest.mark.parametrize("raw", ["01712345678", "+8801712345678", "8801712345678", "০১৭১২৩৪৫৬৭৮", "017-1234 5678"])
def test_phone_normalisation(raw):
    assert normalize_bd_phone(raw) == "8801712345678"


@pytest.mark.parametrize("raw", ["0171234567", "02123456789", "abc", ""])
def test_invalid_phones(raw):
    with pytest.raises(InvalidPhone):
        normalize_bd_phone(raw)


def test_mask_phone():
    assert mask_phone("8801712345678") == "01XXX-XXX678"


def test_sms_segments():
    assert segment_info("Hello")["segments"] == 1
    assert segment_info("ক" * 70)["segments"] == 1
    assert segment_info("ক" * 71)["segments"] == 2
    assert segment_info("ক" * 134)["segments"] == 2
    assert segment_info("ক" * 135)["segments"] == 3
    assert segment_info("a" * 161)["segments"] == 2


def test_redaction_of_logs():
    text = 'apiKey":"SECRET123" sent to 8801712345678 and rafiya@example.org, Bearer abc.def'
    out = redact(text)
    assert "SECRET123" not in out and "12345" not in out and "rafiya@" not in out and "abc.def" not in out
