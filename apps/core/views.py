import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.communities.models import Community, JoinRequest
from apps.communities.permissions import coordinator_community_ids, member_community_ids
from apps.events.forms import ConcernForm
from apps.events.models import ConcernReport, Event, Registration
from apps.events.permissions import get_visible_event_or_404, visible_events

from . import bangla
from .audit import audit
from .logging import get_logger
from .models import SiteSettings

log = get_logger("core")


def home(request):
    if not request.user.is_authenticated:
        return render(request, "core/landing.html", {"dev_login": settings.DEV_LOGIN})
    user = request.user
    now = timezone.now()
    member_ids = member_community_ids(user)
    regs = {r.event_id: r for r in Registration.objects.filter(user=user).select_related("event")}
    upcoming = list(
        visible_events(user)
        .filter(status=Event.Status.PUBLISHED, end_at__gt=now)
        .select_related("community")
        .prefetch_related("co_organisers")
        .order_by("start_at")
    )
    invitations = [e for e in upcoming if e.pk not in regs and e.registration_open]
    mine = [e for e in upcoming if e.pk in regs and regs[e.pk].is_active]
    for event in mine:
        event.my_reg = regs[event.pk]
    hero = mine[0] if mine else (invitations[0] if invitations else None)
    hero_when = ""
    if hero:
        days = (timezone.localdate(hero.start_at) - timezone.localdate()).days
        hero_when = "আজ" if days <= 0 else "আগামীকাল" if days == 1 else f"আর {bangla.bn_digits(days)} দিন"
        hero.my_reg = regs.get(hero.pk)
        mine = [e for e in mine if e.pk != hero.pk]
        invitations = [e for e in invitations if e.pk != hero.pk]
    attended = (
        Registration.objects.filter(user=user, attended=True)
        .select_related("event", "event__community")
        .order_by("-event__start_at")
    )
    context = {
        "communities": Community.objects.filter(pk__in=member_ids).order_by("name"),
        "hero": hero,
        "hero_when": hero_when,
        "invitations": invitations,
        "mine": mine,
        "attended": attended[:3],
        "attended_count": attended.count(),
        "attended_this_year": attended.filter(event__start_at__year=timezone.localtime(now).year).count(),
        "can_propose": Community.objects.filter(pk__in=member_ids, proposals_enabled=True).exclude(status=Community.Status.INACTIVE).exists(),
        "my_proposals": Event.objects.filter(proposed_by=user, status__in=[Event.Status.DRAFT, Event.Status.PROPOSED, Event.Status.REJECTED]),
        "coord_communities": Community.objects.filter(pk__in=coordinator_community_ids(user)),
        "pending_joins": JoinRequest.objects.filter(community_id__in=coordinator_community_ids(user), status=JoinRequest.Status.PENDING).count(),
        "visitor": not member_ids and not user.is_superadmin,
        "my_join_requests": JoinRequest.objects.filter(user=user, status=JoinRequest.Status.PENDING).select_related("community"),
    }
    return render(request, "core/dashboard.html", context)


def privacy(request):
    return render(request, "core/privacy.html")


def conduct(request):
    return render(request, "core/conduct.html")


@login_required
def report_concern(request):
    event = None
    slug = request.GET.get("event") or request.POST.get("event")
    if slug:
        event = get_visible_event_or_404(request.user, slug)
    form = ConcernForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        report = ConcernReport.objects.create(event=event, reporter=request.user, message=form.cleaned_data["message"])
        audit(request.user, "concern.report", report, event.community if event else None)
        site = SiteSettings.get()
        if site.safety_contact_email:
            from apps.notify.providers import send_email

            body = (
                f"আড্ডাখানায় কেউ গোপনে কিছু জানিয়েছেন।\n\nআয়োজন: {event.title if event else '—'}\n"
                f"জানিয়েছেন: {request.user.username}\n\n{form.cleaned_data['message']}\n\nপরিচালনা পাতা: {settings.TOOL_URL}/manage/concerns/"
            )
            send_email(site, site.safety_contact_email, "আড্ডাখানা: নতুন গোপন অভিযোগ", body, transactional=True)
        messages.success(request, "ধন্যবাদ। আপনার বার্তা গোপনে নিরাপত্তা দেখভালকারীর কাছে পৌঁছে গেছে।")
        return redirect(event.get_absolute_url() if event else "core:home")
    return render(request, "core/report.html", {"form": form, "event": event})


@csrf_exempt
@require_POST
def brevo_webhook(request, token):
    """Delivery events from Brevo: mark bounces so we stop emailing dead addresses."""
    if not settings.BREVO_WEBHOOK_TOKEN or token != settings.BREVO_WEBHOOK_TOKEN:
        return HttpResponseForbidden()
    from apps.notify.models import Delivery

    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"ok": False}, status=400)
    events = payload if isinstance(payload, list) else [payload]
    for item in events:
        message_id = item.get("message-id") or item.get("messageId") or ""
        kind = item.get("event", "")
        delivery = Delivery.objects.filter(provider="brevo", provider_id=message_id).select_related("user").first()
        if not delivery:
            continue
        if kind == "delivered":
            delivery.status = Delivery.Status.DELIVERED
        elif kind in ("hard_bounce", "soft_bounce", "blocked", "invalid_email", "spam", "error"):
            delivery.status = Delivery.Status.FAILED
            delivery.error = kind
            if kind in ("hard_bounce", "invalid_email") and delivery.user:
                delivery.user.email_bounced = True
                delivery.user.save(update_fields=["email_bounced"])
        delivery.save(update_fields=["status", "error"])
    return JsonResponse({"ok": True})


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")
