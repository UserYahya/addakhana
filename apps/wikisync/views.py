"""Reviewing and publishing on-wiki changes from the person's own account (no bot)."""
import hashlib
import re
import secrets
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode

from apps.accounts import wikimedia
from apps.core.audit import audit
from apps.core.bangla import bn_digits
from apps.core.models import SiteSettings
from apps.events.models import Event
from apps.events.permissions import can_manage, can_write_notes, get_visible_event_or_404, is_host, registration_for
from apps.notify.services import tool_url

from . import builder
from .api import WikiClient, WikiError, article_url
from .diff import has_changes, line_diff
from .models import WikiEdit

SESSION_KEY = "wiki_publish_token"


# --- connecting the publishing consumer -------------------------------------------


def _token(request) -> str | None:
    data = request.session.get(SESSION_KEY)
    if not data:
        return None
    try:
        expires = datetime.fromisoformat(data["expires_at"])
    except (KeyError, ValueError):
        return None
    if expires <= timezone.now():
        request.session.pop(SESSION_KEY, None)
        return None
    return data["access_token"]


@login_required
def connect(request):
    if not settings.OAUTH_PUBLISH_CLIENT_ID:
        messages.error(request, "উইকিতে প্রকাশের অনুমতি (OAuth কনজিউমার) এখনো কনফিগার করা হয়নি।")
        return redirect("core:home")
    verifier, challenge = wikimedia.pkce_pair()
    state = secrets.token_urlsafe(24)
    nxt = request.GET.get("next", "/")
    if not url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        nxt = "/"
    request.session["wiki_oauth"] = {"state": state, "verifier": verifier, "next": nxt}
    return redirect(wikimedia.authorize_url(settings.OAUTH_PUBLISH_CLIENT_ID, tool_url(reverse("wikisync:callback")), state, challenge))


@login_required
def callback(request):
    pending = request.session.pop("wiki_oauth", None)
    if not pending or request.GET.get("state") != pending["state"] or "code" not in request.GET:
        messages.error(request, "উইকি অ্যাকাউন্ট যুক্ত হয়নি। আবার চেষ্টা করুন।")
        return redirect("core:home")
    try:
        token = wikimedia.exchange_code(
            settings.OAUTH_PUBLISH_CLIENT_ID,
            settings.OAUTH_PUBLISH_CLIENT_SECRET,
            request.GET["code"],
            tool_url(reverse("wikisync:callback")),
            pending["verifier"],
        )
        with WikiClient(token["access_token"]) as wiki:
            name = wiki.username()
    except (wikimedia.OAuthError, WikiError):
        messages.error(request, "উইকি অ্যাকাউন্ট যুক্ত হয়নি। আবার চেষ্টা করুন।")
        return redirect(pending.get("next") or "/")
    if name != request.user.username:
        messages.error(request, f"উইকিতে আপনি {name} হিসেবে লগইন করা আছেন, কিন্তু আড্ডাখানায় {request.user.username}। একই অ্যাকাউন্ট ব্যবহার করুন।")
        return redirect(pending.get("next") or "/")
    # Kept in the session only; refresh tokens are never stored (PLAN.md §2.4).
    request.session[SESSION_KEY] = {"access_token": token["access_token"], "expires_at": token["expires_at"]}
    messages.success(request, "উইকি অ্যাকাউন্ট যুক্ত হলো।")
    return redirect(pending.get("next") or "/")


# --- review and publish -------------------------------------------------------------


def _kind_for(event) -> str:
    if not event.wiki_created:
        return WikiEdit.Kind.CREATE
    if event.status in Event.ENDED_STATUSES or event.has_ended:
        return WikiEdit.Kind.COMPLETE
    return WikiEdit.Kind.NOTES


def _allowed(user, event, kind) -> bool:
    if can_manage(user, event):
        return True
    if is_host(user, event):
        return kind in (WikiEdit.Kind.CREATE, WikiEdit.Kind.NOTES)
    reg = registration_for(user, event)
    return kind == WikiEdit.Kind.NOTES and can_write_notes(user, event, reg)


def _proposed(event, kind, current: str) -> str:
    if kind == WikiEdit.Kind.CREATE:
        page = builder.build_new_page(event)
        # A page first created after the event goes straight to its completed form.
        return builder.apply_post_event(page, event) if event.has_ended else page
    if kind == WikiEdit.Kind.COMPLETE:
        return builder.apply_post_event(current, event)
    return builder.apply_notes(current, event)


def _public_items(event, kind) -> list[str]:
    site = SiteSettings.get()
    if kind == WikiEdit.Kind.CREATE and not event.has_ended:
        return [
            "ধরন, শিরোনাম, আয়োজক সম্প্রদায়, জেলা ও বিভাগ",
            "মাস ও বছর (দিন, সময় ও স্থান নয়)",
            "যোগাযোগের ব্যক্তিদের ব্যবহারকারী নাম",
            "কার্যবিবরণী",
            f"'{site.upcoming_category}' বিষয়শ্রেণী",
        ]
    if kind == WikiEdit.Kind.NOTES:
        return ["সভার নোট"]
    shown = builder.published_participants(event).count()
    hidden = event.registrations.filter(attended=True, publish_name=False).count()
    items = ["তারিখ ও সময়", "ভেন্যু ও এলাকা (পূর্ণ ঠিকানা নয়)", f"উপস্থিত {bn_digits(shown)} জনের ব্যবহারকারী নাম"]
    if hidden:
        items.append(f"আরও {bn_digits(hidden)} জন নাম প্রকাশ করতে চাননি, তাঁদের বাদ রাখা হয়েছে")
    if builder.notes_text(event):
        items.append("সভার নোট")
    items.append(f"'{site.upcoming_category}' বিষয়শ্রেণী সরানো হবে")
    return items


def _absolute(html: str) -> str:
    """Make the wiki's protocol-relative and site-relative URLs work inside the tool."""
    html = re.sub(r'(?<=["\s,])//((?:upload|thumb)\.wikimedia\.org)', r"https://\1", html)
    return re.sub(r'href="/(wiki|w)/', lambda m: f'href="{settings.WIKI_BASE}/{m.group(1)}/', html)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@login_required
def review(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    kind = request.GET.get("kind") or request.POST.get("kind") or _kind_for(event)
    if kind not in WikiEdit.Kind.values or not _allowed(request.user, event, kind):
        raise PermissionDenied
    if kind != WikiEdit.Kind.CREATE and not event.wiki_created:
        kind = WikiEdit.Kind.CREATE
    site = SiteSettings.get()
    title = (request.POST.get("title") or event.wiki_title or event.suggested_wiki_title()).strip()
    error = ""
    page = None
    try:
        with WikiClient() as wiki:
            page = wiki.page(title)
            current = page.content if page.exists else ""
            if kind == WikiEdit.Kind.CREATE and page.exists:
                proposed = current
                error = "exists"
            else:
                proposed = _proposed(event, kind, current)
            preview_html = _absolute(wiki.parse(proposed, title)) if (request.GET.get("tab") == "preview" and proposed) else ""
    except WikiError as exc:
        current, proposed, preview_html = "", "", ""
        error = f"api:{exc.code}"

    token = _token(request)
    summary_default = {
        WikiEdit.Kind.CREATE: f"{site.edit_summary_prefix}: আমন্ত্রণভিত্তিক আয়োজনের পাতা তৈরি",
        WikiEdit.Kind.COMPLETE: f"{site.edit_summary_prefix}: আয়োজন-পরবর্তী তথ্য, অংশগ্রহণকারী ও সভার নোট",
        WikiEdit.Kind.NOTES: f"{site.edit_summary_prefix}: সভার নোট হালনাগাদ",
    }[kind]

    if request.method == "POST" and request.POST.get("action") == "link" and error == "exists" and can_manage(request.user, event):
        event.wiki_title = page.title
        event.wiki_created = True
        event.save(update_fields=["wiki_title", "wiki_created"])
        audit(request.user, "wiki.link", event, event.community, title=page.title)
        messages.success(request, "আগের পাতাটা এই আয়োজনের সঙ্গে যুক্ত হলো।")
        return redirect(event.get_absolute_url())

    if request.method == "POST" and request.POST.get("action") == "publish" and not error:
        if not token:
            # The edit token has expired since the page was opened: ask Wikimedia again and
            # come back to the same review (same kind of edit). The site login is untouched.
            return redirect(f"{reverse('wikisync:connect')}?{urlencode({'next': f'{request.path}?kind={kind}'})}")
        if request.POST.get("fingerprint") != _fingerprint(proposed) or str(page.revid or "") != request.POST.get("base_revid", ""):
            messages.warning(request, "এর মধ্যে পাতা বা তথ্য বদলে গেছে। নতুন পরিবর্তনগুলো দেখে আবার নিশ্চিত করুন।")
        elif not request.POST.get("reviewed"):
            messages.error(request, "প্রকাশের আগে পরিবর্তনগুলো দেখে টিক দিন।")
        else:
            summary = (request.POST.get("summary") or summary_default)[:400]
            return _publish(request, event, kind, page, proposed, summary, token)

    context = {
        "event": event,
        "kind": kind,
        "kind_label": WikiEdit.Kind(kind).label,
        "title": page.title if page else title,
        "page_exists": bool(page and page.exists),
        "page_url": article_url(page.title if page else title),
        "base_revid": (page.revid or "") if page else "",
        "diff": line_diff(current, proposed) if proposed else [],
        "changed": has_changes(current, proposed),
        "preview_html": preview_html,
        "tab": request.GET.get("tab", "diff"),
        "fingerprint": _fingerprint(proposed),
        "public_items": _public_items(event, kind),
        "summary": summary_default,
        "connected": bool(token),
        "error": error,
        "manager": can_manage(request.user, event),
        "history": event.wiki_edits.select_related("published_by")[:10],
    }
    return render(request, "wikisync/review.html", context)


def _publish(request, event, kind, page, proposed, summary, token):
    record = WikiEdit(event=event, kind=kind, title=page.title, published_by=request.user, base_revid=page.revid, summary=summary)
    record.diff_text = "\n".join(f"{r['kind']}\t{r['text']}" for r in line_diff(page.content if page.exists else "", proposed))[:20000]
    try:
        with WikiClient(token) as wiki:
            result = wiki.edit(
                page.title,
                proposed,
                summary,
                assert_user=request.user.username,
                create=kind == WikiEdit.Kind.CREATE,
                base_revid=page.revid,
                base_timestamp=page.timestamp,
                start_timestamp=page.curtimestamp,
            )
    except WikiError as exc:
        record.status = WikiEdit.Status.CONFLICT if exc.code == "editconflict" else WikiEdit.Status.FAILED
        record.error = f"{exc.code}: {exc.info}"[:500]
        record.save()
        if exc.code in ("assertuserfailed", "assertnameduserfailed", "mwoauth-invalid-authorization", "badtoken"):
            request.session.pop("wiki_publish_token", None)
        messages.error(request, "উইকিতে প্রকাশ করা যায়নি: " + exc.code)
        return redirect(f"{reverse('wikisync:review', args=[event.slug])}?kind={kind}")
    record.status = WikiEdit.Status.PUBLISHED
    record.new_revid = result.get("newrevid")
    record.save()
    event.wiki_title = page.title
    event.wiki_created = True
    event.wiki_last_revid = record.new_revid or event.wiki_last_revid
    fields = ["wiki_title", "wiki_created", "wiki_last_revid"]
    if kind == WikiEdit.Kind.COMPLETE:
        event.wiki_completed_at = timezone.now()
        fields.append("wiki_completed_at")
        if event.status == Event.Status.CONCLUDED:
            event.status = Event.Status.FINALISED
            fields.append("status")
    event.save(update_fields=fields)
    audit(request.user, f"wiki.{kind}", event, event.community, title=page.title, revid=record.new_revid)
    messages.success(request, "আপনার অ্যাকাউন্ট থেকে উইকিতে প্রকাশ হলো।")
    return redirect(event.get_absolute_url())
