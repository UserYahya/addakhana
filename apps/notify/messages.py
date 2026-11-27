"""Built-in Bangla message texts. Super admins can override any of them (MessageTemplate)."""

DEFAULTS = {
    "announce": {
        "subject": "আমন্ত্রণ: {title}",
        "email": (
            "প্রিয় {name},\n\n{community} নতুন একটা আয়োজনে আপনাকে ডাকছে।\n\n"
            "{title}\n{date}, {time}\n\nআসবেন কি না, এক ক্লিকে জানিয়ে দিন:\n{link}\n\n"
            "নিরাপত্তার জন্য জায়গা আর বিস্তারিত তথ্য আড্ডাখানায় লগইন করলেই দেখতে পাবেন।\n\n— {tool}"
        ),
        "sms": "{short_title}, {date_short} {time}। আসছেন? নিবন্ধন: {link}",
    },
    "nudge": {
        "subject": "আসছেন তো? {title}",
        "email": "প্রিয় {name},\n\n{title} প্রায় এসে গেল: {date}, {time}।\n\nআসবেন কি না, জানিয়ে দিন:\n{link}\n\n— {tool}",
        "sms": "আসছেন তো? {short_title}, {date_short} {time}। নিবন্ধন: {link}",
    },
    "confirmation": {
        "subject": "নিবন্ধন হয়ে গেছে: {title}",
        "email": (
            "প্রিয় {name},\n\nআপনার নিবন্ধন হয়ে গেছে। আপনার জন্য একটা আসন রাখা আছে।\n\n{title}\n{date}, {time}\n\n"
            "নিমন্ত্রণপত্র, স্থান ও ঢোকার QR কোড:\n{link}\n\nআসতে না পারলে ওখান থেকেই নিবন্ধন বাতিল করে দেবেন।\n\n— {tool}"
        ),
        "sms": "নিবন্ধন হয়ে গেছে: {short_title}, {date_short} {time}। বিস্তারিত: {link}",
    },
    "waitlisted": {
        "subject": "অপেক্ষার তালিকায় আছেন: {title}",
        "email": "প্রিয় {name},\n\n{title}-এর আসন এখন ভরা। আপনি অপেক্ষার তালিকায় আছেন; কেউ বাতিল করলেই জানাব।\n\n{link}\n\n— {tool}",
        "sms": "{short_title}: আপনি অপেক্ষার তালিকায় আছেন। আসন পেলে জানাব।",
    },
    "promoted": {
        "subject": "আসন নিশ্চিত হয়েছে: {title}",
        "email": "প্রিয় {name},\n\nসুখবর! {title}-এ আপনার আসন পাকা হয়েছে।\n{date}, {time}\n\nনিমন্ত্রণপত্র: {link}\n\n— {tool}",
        "sms": "আসন নিশ্চিত: {short_title}, {date_short} {time}। বিস্তারিত: {link}",
    },
    "pending": {
        "subject": "নিবন্ধন অনুমোদনের অপেক্ষায়: {title}",
        "email": "প্রিয় {name},\n\n{title}-এ আপনার নিবন্ধন সমন্বয়কের অনুমোদনের অপেক্ষায়। অনুমোদন পেলেই জানাব।\n\n— {tool}",
        "sms": "",
    },
    "reg_rejected": {
        "subject": "নিবন্ধন অনুমোদন পায়নি: {title}",
        "email": "প্রিয় {name},\n\nদুঃখিত, {title}-এ এবার আপনার নিবন্ধন অনুমোদন পায়নি।\n\n— {tool}",
        "sms": "",
    },
    "change": {
        "subject": "পরিবর্তন: {title}",
        "email": "প্রিয় {name},\n\n{message}\n\nবিস্তারিত: {link}\n\n— {tool}",
        "sms": "{message} বিস্তারিত: {link}",
    },
    "reconfirm": {
        "subject": "এখনও আসছেন? {title}",
        "email": "প্রিয় {name},\n\n{message}\n\nনতুন সময়ে আসতে পারবেন কি না, জানিয়ে দিন:\n{link}\n\n— {tool}",
        "sms": "{message} এখনও আসছেন? জানান: {link}",
    },
    "cancel": {
        "subject": "বাতিল: {title}",
        "email": "প্রিয় {name},\n\n{message}\n\n— {tool}",
        "sms": "দুঃখিত, {date_short}-এর {short_title} বাতিল করা হয়েছে। {link}",
    },
    "reminder": {
        "subject": "মনে করিয়ে দিচ্ছি: {title}",
        "email": "প্রিয় {name},\n\n{when} {title}।\n{date}, {time}\n\nনিমন্ত্রণপত্র, জায়গা আর QR কোড:\n{link}\n\n— {tool}",
        "sms": "{when} {short_title}। জায়গা আর বিস্তারিত: {link}",
    },
    "custom": {
        "subject": "{title}: সমন্বয়কের বার্তা",
        "email": "প্রিয় {name},\n\n{message}\n\n{link}\n\n— {tool}",
        "sms": "{message} {link}",
    },
    "proposal_submitted": {
        "subject": "নতুন প্রস্তাব: {title}",
        "email": "{proposer} একটা আয়োজনের প্রস্তাব দিয়েছেন: {title} ({date})।\n\nদেখে সিদ্ধান্ত দিন:\n{link}\n\n— {tool}",
        "sms": "",
    },
    "proposal_decided": {
        "subject": "আপনার প্রস্তাব: {title}",
        "email": "প্রিয় {name},\n\n{message}\n\n{link}\n\n— {tool}",
        "sms": "",
    },
    "change_request": {
        "subject": "হোস্টের পরিবর্তনের অনুরোধ: {title}",
        "email": "{proposer} {title}-এ কিছু বদলাতে চান।\n\nদেখে সিদ্ধান্ত দিন:\n{link}\n\n— {tool}",
        "sms": "",
    },
    "member_added": {
        "subject": "{community}-এ আপনাকে যোগ করা হয়েছে",
        "email": "প্রিয় {name},\n\n{community}-এর সমন্বয়কেরা আপনাকে সদস্য হিসেবে যোগ করেছেন। এখন থেকে সম্প্রদায়ের আড্ডার আমন্ত্রণ পাবেন।\n\n{link}\n\n— {tool}",
        "sms": "",
    },
    "join_decided": {
        "subject": "{community}: আপনার অনুরোধ",
        "email": "প্রিয় {name},\n\n{message}\n\n{link}\n\n— {tool}",
        "sms": "",
    },
    "wiki_pending": {
        "subject": "উইকি পাতাটা পুরো করুন: {title}",
        "email": "{title} শেষ হলো। উইকি পাতা পুরো করার পরিবর্তনগুলো তৈরি; দেখে নিয়ে প্রকাশ করুন:\n{link}\n\n— {tool}",
        "sms": "",
    },
    "email_verify": {
        "subject": "ইমেইল ঠিকানা নিশ্চিত করুন",
        "email": "প্রিয় {name},\n\nআড্ডাখানায় এই ঠিকানা ব্যবহার করতে নিচের লিংকে যান (৭ দিন কাজ করবে):\n{link}\n\nআপনি না চেয়ে থাকলে ইমেইলটা এড়িয়ে যান।\n\n— {tool}",
        "sms": "",
    },
    "otp": {"subject": "", "email": "", "sms": "আড্ডাখানা যাচাই কোড: {code} (১০ মিনিট বৈধ)"},
}

# Kinds that are announcements (subject to "new event" preferences, DND and quiet hours).
PROMOTIONAL_KINDS = {"announce", "nudge"}
# Kinds about events the person registered for ("updates" preferences).
UPDATE_KINDS = {"change", "reconfirm", "cancel", "reminder", "custom", "confirmation", "waitlisted", "promoted"}


class _SafeDict(dict):
    def __missing__(self, key):
        return ""


def template_for(key: str, channel: str) -> tuple[str, str]:
    """Return (subject, body) for a message key and channel ('email' or 'sms')."""
    from .models import MessageTemplate

    override = MessageTemplate.objects.filter(key=key, channel=channel).first()
    if override:
        return override.subject, override.body
    base = DEFAULTS.get(key, DEFAULTS["custom"])
    return base.get("subject", ""), base.get(channel, "")


def render(text: str, context: dict) -> str:
    return (text or "").format_map(_SafeDict(context)).strip()
