"""Building and updating the on-wiki event page (PLAN.md §8 and Appendix A).

Before the event the page never contains the day, time, venue or participants.
After the event the tool fills them in, changing only what it owns.
"""
import re

import mwparserfromhell
from django.conf import settings
from django.utils import timezone

from apps.core.models import SiteSettings

P_START = "<!-- আড্ডাখানা:অংশগ্রহণকারী:শুরু (এই অংশটি টুল থেকে হালনাগাদ হয়) -->"
P_END = "<!-- আড্ডাখানা:অংশগ্রহণকারী:শেষ -->"
N_START = "<!-- আড্ডাখানা:নোট:শুরু -->"
N_END = "<!-- আড্ডাখানা:নোট:শেষ -->"
_P_START_RE = re.compile(r"<!--\s*আড্ডাখানা:অংশগ্রহণকারী:শুরু[^>]*-->")
_P_END_RE = re.compile(r"<!--\s*আড্ডাখানা:অংশগ্রহণকারী:শেষ\s*-->")
_N_START_RE = re.compile(r"<!--\s*আড্ডাখানা:নোট:শুরু\s*-->")
_N_END_RE = re.compile(r"<!--\s*আড্ডাখানা:নোট:শেষ\s*-->")

PRIVATE_NOTICE = "নিরাপত্তার কারণে অংশগ্রহণকারীদের তালিকা আয়োজন শেষ হওয়ার পর প্রকাশ করা হবে।"


def _norm(name: str) -> str:
    return " ".join(str(name).replace("_", " ").split()).strip()


def _user_link(user) -> str:
    return f"[[User:{user.username}|{user.name}]]"


def infobox_params(event, stage: str) -> list[tuple[str, str]]:
    """Ordered (parameter, value) pairs. stage is 'pre' (before/while upcoming) or 'post'."""
    m = SiteSettings.get().mapping()
    start = timezone.localtime(event.start_at)
    end = timezone.localtime(event.end_at)
    organisers = [event.community, *event.co_organisers.all()][:3]
    contacts = list(event.contacts.all()[:3])
    params = [
        (m["kind"], event.kind),
        (m["mode"], event.mode),
        (m["title"], event.title),
    ]
    if event.subtitle:
        params.append((m["subtitle"], event.subtitle))
    for i in range(3):
        params.append((m[f"organiser{i + 1}"], organisers[i].name if i < len(organisers) else ""))
    if event.partner:
        params.append((m["partner"], event.partner))
    if event.is_offline:
        if stage == "post":
            params.append((m["venue"], event.venue_name))
            params.append((m["area"], event.area))
        else:
            params.append((m["venue"], m["venue_placeholder"]))
            params.append((m["area"], ""))
    params.append((m["district"], event.district))
    params.append((m["division"], event.division))
    params.append((m["day"], str(start.day) if stage == "post" else ""))
    params.append((m["month"], str(start.month)))
    params.append((m["year"], str(start.year)))
    if stage == "post":
        params += [
            (m["start_hour"], f"{start.hour:02d}"),
            (m["start_minute"], f"{start.minute:02d}"),
            (m["end_hour"], f"{end.hour:02d}"),
            (m["end_minute"], f"{end.minute:02d}"),
        ]
    for i in range(3):
        params.append((m[f"contact{i + 1}"], _user_link(contacts[i]) if i < len(contacts) else ""))
    if event.facebook_event_id:
        params.append((m["facebook"], event.facebook_event_id))
    if event.hashtag:
        params.append((m["hashtag"], event.hashtag))
    return params


def _infobox_text(template_name: str, params) -> str:
    width = max(len(name) for name, _ in params) + 1
    lines = [f"{{{{{template_name}"]
    for name, value in params:
        lines.append(f"| {name.ljust(width)}= {value}".rstrip())
    lines.append("}}")
    return "\n".join(lines)


def participant_lines(registrations) -> str:
    m = SiteSettings.get().mapping()
    rows = []
    for reg in registrations:
        rows.append(
            f"# {{{{{m['participant_template']}|{m['participant_name']}={reg.user.name}|{m['participant_user']}={reg.user.username}}}}}"
        )
    return "\n".join(rows)


def published_participants(event):
    return (
        event.registrations.filter(attended=True, publish_name=True, user__is_active=True)
        .select_related("user")
        .order_by("checked_in_at", "pk")
    )


def notes_text(event) -> str:
    latest = event.note_revisions.first()
    return latest.body.strip() if latest else ""


def build_new_page(event) -> str:
    site = SiteSettings.get()
    m = site.mapping()
    tool_link = f"{settings.TOOL_URL}{event.get_absolute_url()}"
    parts = [_infobox_text(m["template"], infobox_params(event, "pre"))]
    intro = event.intro.strip() if event.intro else f"'''[[{event.community.name}]]''' আয়োজিত {event.kind}।"
    if event.has_ended:
        parts.append(f"{intro} এটি একটি আমন্ত্রণভিত্তিক আয়োজন ছিল।")
    else:
        parts.append(
            f"{intro} এটি একটি আমন্ত্রণভিত্তিক আয়োজন; সম্প্রদায়ের সদস্যরা [{tool_link} {site.tool_name}য়] প্রবেশ করে নিবন্ধন করতে পারবেন।"
        )
    if event.agenda_items:
        parts.append(f"== {m['section_agenda']} ==\n" + "\n".join(f"# {item}" for item in event.agenda_items))
    parts.append(f"== {m['section_participants']} ==\n{P_START}\n{PRIVATE_NOTICE}\n{P_END}")
    parts.append(f"[[বিষয়শ্রেণী:{site.upcoming_category}]]")
    return "\n\n".join(parts) + "\n"


def _find_infobox(code, template_name):
    for tpl in code.filter_templates(recursive=False):
        if _norm(tpl.name) == _norm(template_name):
            return tpl
    return None


def _set_params(tpl, params):
    # preserve_spacing keeps each parameter's existing alignment and line breaks,
    # and copies the template's layout for parameters that are new.
    for name, value in params:
        tpl.add(name, value, preserve_spacing=True)
        param = tpl.get(name)
        text = str(param.value)
        if value and not text[:1].isspace():
            # A previously empty "| দিন =" keeps no leading space; add one for readability.
            param.value = " " + text


def _replace_region(text: str, start_re, end_re, start_mark, end_mark, body: str, section_heading: str) -> str:
    s, e = start_re.search(text), end_re.search(text)
    block = f"{start_mark}\n{body}\n{end_mark}" if body else f"{start_mark}\n{end_mark}"
    if s and e and s.start() < e.start():
        return text[: s.start()] + block + text[e.end():]
    # No markers yet (page made by hand): replace the body of the section, or add the section.
    heading_re = re.compile(rf"^==\s*{re.escape(section_heading)}\s*==\s*$", re.M)
    h = heading_re.search(text)
    if h:
        nxt = re.compile(r"^==[^=].*==\s*$|^\[\[(?:বিষয়শ্রেণী|Category):", re.M).search(text, h.end())
        end = nxt.start() if nxt else len(text)
        return text[: h.end()] + "\n" + block + "\n\n" + text[end:].lstrip("\n")
    return _insert_before_categories(text, f"== {section_heading} ==\n{block}")


def _insert_before_categories(text: str, block: str) -> str:
    cat = re.compile(r"^\[\[(?:বিষয়শ্রেণী|Category):", re.M).search(text)
    if cat:
        return text[: cat.start()].rstrip("\n") + "\n\n" + block + "\n\n" + text[cat.start():]
    return text.rstrip("\n") + "\n\n" + block + "\n"


def _remove_category(text: str, category: str) -> str:
    pattern = re.compile(r"^\[\[\s*(?:বিষয়শ্রেণী|Category)\s*:\s*" + re.escape(category).replace(r"\ ", r"[ _]") + r"\s*(\|[^\]]*)?\]\]\s*\n?", re.M)
    return pattern.sub("", text)


def apply_post_event(wikitext: str, event, include_participants=True, include_notes=True) -> str:
    """Fill in the date, time and venue, the participant list and the notes."""
    site = SiteSettings.get()
    m = site.mapping()
    code = mwparserfromhell.parse(wikitext)
    tpl = _find_infobox(code, m["template"])
    if tpl is not None:
        wanted = {m[k] for k in ("venue", "area", "day", "month", "year", "start_hour", "start_minute", "end_hour", "end_minute")}
        _set_params(tpl, [(n, v) for n, v in infobox_params(event, "post") if n in wanted])
    text = str(code)
    if include_participants:
        lines = participant_lines(published_participants(event))
        text = _replace_region(text, _P_START_RE, _P_END_RE, P_START, P_END, lines, m["section_participants"])
    if include_notes:
        text = apply_notes(text, event)
    if event.commons_category and m["commons_template"] not in text:
        text = _insert_before_categories(text, f"== {m['section_gallery']} ==\n{{{{{m['commons_template']}|{event.commons_category}}}}}")
    text = _remove_category(text, site.upcoming_category)
    return text.rstrip("\n") + "\n"


def apply_notes(wikitext: str, event) -> str:
    site = SiteSettings.get()
    body = notes_text(event)
    if not body:
        return wikitext
    lines = []
    for line in body.splitlines():
        line = line.rstrip()
        if not line:
            continue
        lines.append(line if line.startswith(("*", "#", ":", "=")) else f"* {line}")
    return _replace_region(wikitext, _N_START_RE, _N_END_RE, N_START, N_END, "\n".join(lines), site.notes_heading)


def find_participant_usernames(wikitext: str) -> list[str]:
    """Usernames in {{অংশগ্রহণকারী|ব্যবহারকারী=…}} entries (for importing past attendees)."""
    m = SiteSettings.get().mapping()
    names = []
    for tpl in mwparserfromhell.parse(wikitext).filter_templates():
        if _norm(tpl.name) == _norm(m["participant_template"]) and tpl.has(m["participant_user"]):
            value = _norm(tpl.get(m["participant_user"]).value.strip_code())
            if value and value not in names:
                names.append(value)
    return names


def manual_signups(wikitext: str) -> list[str]:
    """Participant entries added outside the tool's managed region (before the event)."""
    s, e = _P_START_RE.search(wikitext), _P_END_RE.search(wikitext)
    outside = wikitext
    if s and e:
        outside = wikitext[: s.start()] + wikitext[e.end():]
    return find_participant_usernames(outside)
