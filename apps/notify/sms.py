"""Bangladeshi phone numbers and SMS segment counting."""
import re

_GSM7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
_GSM7_EXT = set("^{}\\[~]|€")

_PHONE_RE = re.compile(r"^(?:\+?88)?0?(1[3-9]\d{8})$")


class InvalidPhone(ValueError):
    pass


def normalize_bd_phone(value: str) -> str:
    """Accept 01XXXXXXXXX, +8801XXXXXXXXX or 8801XXXXXXXXX; return 8801XXXXXXXXX."""
    digits = re.sub(r"[\s\-()]", "", value or "")
    digits = digits.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
    match = _PHONE_RE.match(digits)
    if not match:
        raise InvalidPhone(value)
    return "880" + match.group(1)


def mask_phone(phone: str) -> str:
    """8801712345678 → 01XXX-XXX678."""
    if not phone:
        return ""
    local = phone[-11:] if len(phone) >= 11 else phone
    return f"{local[:2]}XXX-XXX{local[-3:]}"


def is_gsm7(text: str) -> bool:
    return all(ch in _GSM7 or ch in _GSM7_EXT for ch in text)


def segment_info(text: str) -> dict:
    """Characters, encoding and the number of SMS parts the text needs."""
    if is_gsm7(text):
        length = sum(2 if ch in _GSM7_EXT else 1 for ch in text)
        single, multi, encoding = 160, 153, "GSM"
    else:
        # UCS-2: characters outside the BMP take two code units
        length = sum(2 if ord(ch) > 0xFFFF else 1 for ch in text)
        single, multi, encoding = 70, 67, "Unicode"
    segments = 1 if length <= single else -(-length // multi)
    return {"length": length, "encoding": encoding, "segments": max(segments, 1), "per_segment": single if segments == 1 else multi}
