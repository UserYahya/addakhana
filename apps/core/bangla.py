"""Bangla formatting: numerals, dates, times and the Bangladesh (Bangabda) calendar."""
import calendar
from datetime import date, datetime

from django.utils import timezone

_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")

MONTHS = [
    "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন",
    "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর",
]
MONTHS_SHORT = ["জানু", "ফেব্রু", "মার্চ", "এপ্রি", "মে", "জুন", "জুলাই", "আগ", "সেপ্টে", "অক্টো", "নভে", "ডিসে"]
WEEKDAYS = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]
WEEKDAYS_SHORT = ["সোম", "মঙ্গল", "বুধ", "বৃহ", "শুক্র", "শনি", "রবি"]
BANGLA_MONTHS = [
    "বৈশাখ", "জ্যৈষ্ঠ", "আষাঢ়", "শ্রাবণ", "ভাদ্র", "আশ্বিন",
    "কার্তিক", "অগ্রহায়ণ", "পৌষ", "মাঘ", "ফাল্গুন", "চৈত্র",
]


def bn_digits(value) -> str:
    return str(value).translate(_DIGITS)


def _local(value):
    if isinstance(value, datetime) and timezone.is_aware(value):
        return timezone.localtime(value)
    return value


def bangabda(d: date) -> tuple[int, int, int]:
    """Bangladesh revised calendar (2019): the year starts on 14 April.

    Months 1–6 have 31 days, months 7–10 and 12 have 30, and Falgun (11) has
    29 days, or 30 when the Gregorian year it falls in is a leap year.
    """
    if isinstance(d, datetime):
        d = _local(d).date()
    start = date(d.year, 4, 14)
    if d < start:
        start = date(d.year - 1, 4, 14)
    year = start.year - 593
    lengths = [31] * 6 + [30, 30, 30, 30, 30 if calendar.isleap(start.year + 1) else 29, 30]
    remaining = (d - start).days
    month = 0
    while remaining >= lengths[month]:
        remaining -= lengths[month]
        month += 1
    return year, month + 1, remaining + 1


def bangabda_text(d) -> str:
    y, m, day = bangabda(d)
    return f"{bn_digits(day)} {BANGLA_MONTHS[m - 1]} {bn_digits(y)}"


def period_of_day(hour: int) -> str:
    if 4 <= hour < 6:
        return "ভোর"
    if 6 <= hour < 12:
        return "সকাল"
    if 12 <= hour < 15:
        return "দুপুর"
    if 15 <= hour < 18:
        return "বিকাল"
    if 18 <= hour < 20:
        return "সন্ধ্যা"
    return "রাত"


def bn_time(value, with_period=True) -> str:
    """`বিকাল ৩টা`, `সন্ধ্যা ৬:৩০`."""
    if value is None:
        return ""
    value = _local(value)
    hour, minute = value.hour, value.minute
    h12 = hour % 12 or 12
    clock = f"{bn_digits(h12)}টা" if minute == 0 else f"{bn_digits(h12)}:{bn_digits(f'{minute:02d}')}"
    return f"{period_of_day(hour)} {clock}" if with_period else clock


def bn_date(value, weekday=True) -> str:
    """`শনিবার, ১২ ডিসেম্বর ২০২৬`."""
    if value is None:
        return ""
    value = _local(value)
    text = f"{bn_digits(value.day)} {MONTHS[value.month - 1]} {bn_digits(value.year)}"
    if weekday:
        text = f"{WEEKDAYS[value.weekday()]}, {text}"
    return text


def bn_date_short(value) -> str:
    """`১২ ডিসেম্বর`."""
    if value is None:
        return ""
    value = _local(value)
    return f"{bn_digits(value.day)} {MONTHS[value.month - 1]}"


def bn_month_year(value) -> str:
    value = _local(value)
    return f"{MONTHS[value.month - 1]} {bn_digits(value.year)}"


def bn_time_range(start, end) -> str:
    if not start:
        return ""
    if not end:
        return bn_time(start)
    return f"{bn_time(start)} – {bn_time(end)}"


def bn_number(value) -> str:
    """Thousands separators in the South Asian style, Bangla digits: ১,২৪০."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return bn_digits(value)
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return sign + bn_digits(s)
