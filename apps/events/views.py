import csv

import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.models import User, normalize_username
from apps.communities.models import Community
from apps.communities.permissions import coordinator_community_ids, is_member, member_community_ids
from apps.core import bangla
from apps.core.audit import audit
from apps.core.models import SiteSettings
from apps.notify.services import estimate_sms, notify, sms_remaining, tool_url
from apps.notify.sms import mask_phone

from . import services
from .forms import (
    CancelForm,
    ChangeRequestForm,
    CustomMessageForm,
    EventForm,
    HostEventForm,
    NotesForm,
    NotifyChangeForm,
    PublishForm,
    QuestionFormSet,
    RegistrationForm,
    ReviewForm,
)
from .ics import build_ics
from .links import read_invite_token
from .models import ChangeRequest, Event, EventReview, EventRevision, NoteRevision, Registration
from .permissions import (
    can_checkin,
    can_manage,
    can_see_venue,
    can_view,
    can_write_notes,
    get_visible_event_or_404,
    is_host,
    registration_for,
    visible_events,
)


def _manageable_communities(user):
    qs = Community.objects.exclude(status=Community.Status.INACTIVE)
    return qs if user.is_superadmin else qs.filter(pk__in=coordinator_community_ids(user))


def _proposable_communities(user):
    return Community.objects.exclude(status=Community.Status.INACTIVE).filter(
        pk__in=member_community_ids(user), proposals_enabled=True
    )


def _wants_json(request) -> bool:
    return request.headers.get("x-requested-with") == "fetch"


def _safe_next(request, default: str) -> str:
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        return nxt
    return default


def _sms_available(site) -> bool:
    return site.feature_phone and site.sms_provider != SiteSettings.SmsProvider.OFF


def qr_svg(data: str) -> str:
    """A scalable QR code: viewBox only (no fixed size), the standard 4-module quiet zone,
    and crisp module edges, so CSS can size it without cropping or blurring."""
    svg = segno.make(data, error="m").svg_inline(scale=1, border=4, dark="#000000", light="#ffffff", omitsize=True)
    return svg.replace("<svg ", '<svg shape-rendering="crispEdges" preserveAspectRatio="xMidYMid meet" ', 1)


# --- coordinator overview ------------------------------------------------------


@login_required
def manage_list(request):
    communities = _manageable_communities(request.user)
    if not communities.exists():
        raise PermissionDenied
    events = Event.objects.filter(community__in=communities).select_related("community")
    now = timezone.now()
    context = {
        "communities": communities,
        "proposals": events.filter(status=Event.Status.PROPOSED).order_by("start_at"),
        "drafts": events.filter(status=Event.Status.DRAFT).order_by("start_at"),
        "upcoming": events.filter(status=Event.Status.PUBLISHED, end_at__gt=now).order_by("start_at"),
        "wiki_pending": events.filter(status=Event.Status.CONCLUDED).order_by("-start_at"),
        "past": events.filter(status__in=[Event.Status.FINALISED, Event.Status.CANCELLED]).order_by("-start_at")[:20],
        "change_requests": ChangeRequest.objects.filter(event__community__in=communities, status=ChangeRequest.Status.PENDING),
    }
    return render(request, "events/manage.html", context)


# --- create and edit ------------------------------------------------------------


def _questions_enabled():
    return SiteSettings.get().feature_questions


@login_required
def event_create(request, proposal=False):
    user = request.user
    communities = _proposable_communities(user) if proposal else _manageable_communities(user)
    if not communities.exists():
        raise PermissionDenied
    initial = {}
    slug = request.GET.get("community")
    if slug:
        chosen = communities.filter(slug=slug).first()
        if chosen:
            initial["community"] = chosen
            communities = communities.filter(pk=chosen.pk) | communities
    questions_enabled = _questions_enabled()
    form = EventForm(
        request.POST or None, initial=initial, communities=communities, user=user, proposal=proposal, questions_enabled=questions_enabled
    )
    formset = QuestionFormSet(request.POST or None, instance=Event(), prefix="q") if questions_enabled else None
    if request.method == "POST" and form.is_valid() and (formset is None or formset.is_valid()):
        with transaction.atomic():
            form.instance.created_by = user
            if proposal:
                form.instance.proposed_by = user
            event = form.save()
            if formset is not None:
                formset.instance = event
                formset.save()
            audit(user, "proposal.draft" if proposal else "event.create", event, event.community)
        return _after_save(request, event, proposal)
    return render(
        request,
        "events/form.html",
        {"form": form, "formset": formset, "proposal": proposal, "creating": True, "site": SiteSettings.get()},
    )


def _after_save(request, event, proposal):
    action = request.POST.get("action", "draft")
    if proposal and action == "submit":
        services.submit_proposal(event, request.user)
        messages.success(request, "প্রস্তাব জমা হলো। সমন্বয়কেরা দেখে জানাবেন।")
        return redirect(event.get_absolute_url())
    if not proposal and action == "publish":
        return redirect("events:publish", event.slug)
    messages.success(request, "খসড়া সেভ হয়েছে।")
    return redirect("events:edit", event.slug)


@login_required
def event_edit(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    user = request.user
    manager = can_manage(user, event)
    proposer = event.proposed_by_id == user.pk and event.status in (Event.Status.DRAFT, Event.Status.REJECTED)
    host = is_host(user, event) and not manager
    if not (manager or proposer or host):
        raise PermissionDenied
    if event.status in Event.ENDED_STATUSES and not manager:
        raise PermissionDenied

    if host and not proposer:
        form = HostEventForm(request.POST or None, instance=event)
        if request.method == "POST" and form.is_valid():
            form.save()
            audit(user, "event.host_edit", event, event.community)
            messages.success(request, "পরিবর্তন সেভ হয়েছে।")
            return redirect(event.get_absolute_url())
        return render(request, "events/host_form.html", {"event": event, "form": form})

    questions_enabled = _questions_enabled()
    communities = Community.objects.filter(pk=event.community_id)
    form = EventForm(
        request.POST or None,
        instance=event,
        communities=communities,
        user=user,
        proposal=not manager,
        questions_enabled=questions_enabled,
    )
    formset = QuestionFormSet(request.POST or None, instance=event, prefix="q") if questions_enabled else None
    if request.method == "POST" and form.is_valid() and (formset is None or formset.is_valid()):
        before = services.snapshot(event)
        with transaction.atomic():
            event = form.save()
            if formset is not None:
                formset.save()
            audit(user, "event.edit", event, event.community)
        if event.status == Event.Status.PUBLISHED:
            rev = services.record_changes(event, before, user)
            if rev and event.registrations.filter(status__in=Registration.ACTIVE).exists():
                return redirect("events:notify_change", event.slug, rev.pk)
            messages.success(request, "পরিবর্তন সেভ হয়েছে।")
            return redirect(event.get_absolute_url())
        return _after_save(request, event, proposal=not manager)
    return render(
        request,
        "events/form.html",
        {"form": form, "formset": formset, "event": event, "proposal": not manager, "creating": False, "site": SiteSettings.get()},
    )


def _missing_for_publish(event) -> list[str]:
    missing = []
    if event.is_offline and not event.venue_name:
        missing.append("ভেন্যু")
    if not event.district:
        missing.append("জেলা")
    if event.start_at <= timezone.now():
        missing.append("ভবিষ্যতের তারিখ")
    return missing


@login_required
def event_publish(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event) or event.status not in (Event.Status.DRAFT, Event.Status.PROPOSED):
        raise PermissionDenied
    site = SiteSettings.get()
    form = PublishForm(request.POST or None)
    if not _sms_available(site):
        form.fields.pop("notify_sms")
    missing = _missing_for_publish(event)
    if request.method == "POST" and form.is_valid() and not missing:
        services.publish(event, request.user, form.cleaned_data.get("notify_email", False), form.cleaned_data.get("notify_sms", False))
        messages.success(request, "আয়োজন প্রকাশ হয়েছে।")
        if not event.wiki_created:
            return redirect("wikisync:review", event.slug)
        return redirect(event.get_absolute_url())
    estimate = estimate_sms(event, "members", "announce") if _sms_available(site) else None
    recipients = sum(c.active_members().count() for c in event.organiser_communities())
    return render(
        request,
        "events/publish.html",
        {"event": event, "form": form, "missing": missing, "estimate": estimate, "recipients": recipients},
    )


@login_required
@require_POST
def event_submit(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if event.proposed_by_id != request.user.pk or event.status not in (Event.Status.DRAFT, Event.Status.REJECTED):
        raise PermissionDenied
    services.submit_proposal(event, request.user)
    messages.success(request, "প্রস্তাব জমা হলো।")
    return redirect(event.get_absolute_url())


@login_required
def event_review(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event) or event.status != Event.Status.PROPOSED:
        raise PermissionDenied
    if event.proposed_by_id == request.user.pk and not request.user.is_superadmin:
        messages.info(request, "নিজের প্রস্তাব নিজে অনুমোদন করা যায় না; অন্য কোনো সমন্বয়ক দেখবেন।")
        return redirect(event.get_absolute_url())
    site = SiteSettings.get()
    form = ReviewForm(request.POST or None)
    if not _sms_available(site):
        form.fields.pop("notify_sms")
    if request.method == "POST" and form.is_valid():
        decision = request.POST.get("decision")
        comment = form.cleaned_data["comment"]
        proposer = event.proposed_by
        if decision == "approve":
            missing = _missing_for_publish(event)
            if missing:
                messages.error(request, "প্রকাশের আগে এগুলো দরকার: " + ", ".join(missing))
                return redirect("events:review", event.slug)
            event.host = proposer
            event.save(update_fields=["host"])
            if proposer:
                event.contacts.add(proposer)
            EventReview.objects.create(event=event, reviewer=request.user, decision=EventReview.Decision.APPROVE, comment=comment)
            services.publish(event, request.user, form.cleaned_data.get("notify_email", False), form.cleaned_data.get("notify_sms", False))
            text = "আপনার প্রস্তাবে সমন্বয়কেরা রাজি, আয়োজনটা প্রকাশও হয়ে গেছে। আপনি এখন এর হোস্ট।"
            messages.success(request, "প্রস্তাব অনুমোদন পেল, আয়োজনও প্রকাশ হলো।")
        elif decision == "changes":
            event.status = Event.Status.DRAFT
            event.save(update_fields=["status"])
            EventReview.objects.create(event=event, reviewer=request.user, decision=EventReview.Decision.CHANGES, comment=comment)
            text = "সমন্বয়কেরা আপনার প্রস্তাবে কিছু বদল চেয়েছেন। ঠিক করে আবার জমা দিন।"
            messages.success(request, "প্রস্তাবককে বদল করতে বলা হলো।")
        elif decision == "reject":
            event.status = Event.Status.REJECTED
            event.save(update_fields=["status"])
            EventReview.objects.create(event=event, reviewer=request.user, decision=EventReview.Decision.REJECT, comment=comment)
            text = "দুঃখিত, এবার আপনার প্রস্তাবটা এবার অনুমোদন পায়নি।"
            messages.success(request, "প্রস্তাব নাকচ করা হয়েছে।")
        else:
            raise PermissionDenied
        audit(request.user, f"proposal.{decision}", event, event.community)
        if proposer:
            if comment:
                text += f"\n\nসমন্বয়কের মন্তব্য: {comment}"
            notify(
                "proposal_decided",
                "user",
                event=event,
                user=proposer,
                message=text,
                created_by=request.user,
                context={"link": tool_url(event.get_absolute_url())},
            )
        if decision == "approve" and not event.wiki_created:
            return redirect("wikisync:review", event.slug)
        return redirect("events:manage")
    proposer = event.proposed_by
    previous = Event.objects.filter(proposed_by=proposer).exclude(pk=event.pk) if proposer else Event.objects.none()
    context = {
        "event": event,
        "form": form,
        "proposer": proposer,
        "previous": previous,
        "previous_approved": previous.filter(reviews__decision=EventReview.Decision.APPROVE).distinct().count(),
        "estimate": estimate_sms(event, "members", "announce") if _sms_available(site) else None,
        "recipients": sum(c.active_members().count() for c in event.organiser_communities()),
        "queue": Event.objects.filter(community=event.community, status=Event.Status.PROPOSED).exclude(pk=event.pk),
        "missing": _missing_for_publish(event),
    }
    return render(request, "events/review.html", context)


@login_required
def notify_change(request, slug, rev_id):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    rev = get_object_or_404(EventRevision, pk=rev_id, event=event)
    site = SiteSettings.get()
    registrants = event.registrations.filter(status__in=Registration.ACTIVE).count()
    form = NotifyChangeForm(request.POST or None, initial={"message": services.describe_change(rev.changes, event)})
    if not _sms_available(site):
        form.fields.pop("sms")
    if request.method == "POST":
        if request.POST.get("skip"):
            messages.info(request, "কাউকে জানানো হলো না।")
            return redirect(event.get_absolute_url())
        if form.is_valid():
            kind = "reconfirm" if form.cleaned_data.get("reconfirm") else "change"
            notify(
                kind,
                "registrants",
                event=event,
                email=form.cleaned_data.get("email", False),
                sms=form.cleaned_data.get("sms", False),
                message=form.cleaned_data["message"],
                created_by=request.user,
            )
            rev.notified = True
            rev.save(update_fields=["notified"])
            messages.success(request, f"{bangla.bn_digits(registrants)} জনকে জানানো হচ্ছে।")
            return redirect(event.get_absolute_url())
    return render(request, "events/notify_change.html", {"event": event, "rev": rev, "form": form, "registrants": registrants})


@login_required
def event_cancel(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event) or event.status != Event.Status.PUBLISHED:
        raise PermissionDenied
    site = SiteSettings.get()
    form = CancelForm(request.POST or None)
    if not _sms_available(site):
        form.fields.pop("sms")
    if request.method == "POST" and form.is_valid():
        services.cancel_event(event, request.user, form.cleaned_data["message"], form.cleaned_data.get("email", False), form.cleaned_data.get("sms", False))
        messages.success(request, "আয়োজন বাতিল হয়েছে।")
        return redirect(event.get_absolute_url())
    return render(request, "events/cancel.html", {"event": event, "form": form})


@login_required
def event_message(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    manager = can_manage(request.user, event)
    if not (manager or is_host(request.user, event)):
        raise PermissionDenied
    site = SiteSettings.get()
    form = CustomMessageForm(request.POST or None)
    if not manager or not _sms_available(site):
        form.fields.pop("sms")
    if not manager:
        form.fields["audience"].choices = form.fields["audience"].choices[:2]
    if request.method == "POST" and form.is_valid():
        notify(
            "custom",
            form.cleaned_data["audience"],
            event=event,
            email=form.cleaned_data.get("email", False),
            sms=form.cleaned_data.get("sms", False),
            message=form.cleaned_data["message"],
            created_by=request.user,
            transactional=form.cleaned_data["audience"] != "members",
        )
        audit(request.user, "event.message", event, event.community, audience=form.cleaned_data["audience"])
        messages.success(request, "বার্তা যাচ্ছে।")
        return redirect(event.get_absolute_url())
    return render(request, "events/message.html", {"event": event, "form": form, "manager": manager, "remaining": sms_remaining(event.community)})


# --- the member's side -----------------------------------------------------------


@login_required
def event_detail(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    user = request.user
    reg = registration_for(user, event)
    manager = can_manage(user, event)
    attendees = []
    if manager or (event.show_attendees and reg and reg.status == Registration.Status.CONFIRMED):
        attendees = event.registrations.filter(status=Registration.Status.CONFIRMED).select_related("user")
    latest_note = event.note_revisions.select_related("author").first()
    context = {
        "event": event,
        "reg": reg,
        "manager": manager,
        "host": is_host(user, event),
        "checkin": can_checkin(user, event),
        "show_venue": can_see_venue(user, event, reg),
        "attendees": attendees,
        "confirmed": event.confirmed_count,
        "latest_note": latest_note,
        "can_notes": event.start_at <= timezone.now() and can_write_notes(user, event, reg),
        "can_claim": reg is not None
        and reg.status == Registration.Status.CONFIRMED
        and not reg.attended
        and not reg.claimed_attendance
        and event.start_at <= timezone.now(),
        "pending_requests": event.change_requests.filter(status=ChangeRequest.Status.PENDING) if manager else [],
        "unnotified": event.revisions.filter(notified=False).first() if manager else None,
        "wiki_url": _wiki_url(event),
    }
    return render(request, "events/detail.html", context)


def _wiki_url(event):
    from apps.wikisync.api import article_url

    return article_url(event.wiki_title) if event.wiki_created and event.wiki_title else ""


def _questions_for(event):
    return list(event.questions.all()) if _questions_enabled() else []


@login_required
def event_register(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    if reg and reg.is_active:
        return redirect("events:ticket", event.slug)
    if not event.registration_open:
        messages.error(request, "এই আয়োজনে নিবন্ধন বন্ধ হয়ে গেছে।")
        return redirect(event.get_absolute_url())
    questions = _questions_for(event)
    quick = request.method == "POST" and request.POST.get("quick") and any(q.required for q in questions)
    # A one-click "আসছি" on an event with required questions just opens the form, without errors.
    form = RegistrationForm(None if quick else (request.POST or None), questions=questions)
    if request.method == "POST" and not quick and form.is_valid():
        try:
            reg = services.register(event, request.user, form.answers(), form.cleaned_data.get("publish_name", False))
        except services.RegistrationClosed:
            messages.error(request, "এই আয়োজনে নিবন্ধন বন্ধ হয়ে গেছে।")
            return redirect(event.get_absolute_url())
        except services.EventFull:
            messages.error(request, "দুঃখিত, সব আসন ভরে গেছে।")
            return redirect(event.get_absolute_url())
        if reg.status == Registration.Status.CONFIRMED:
            messages.success(request, "নিবন্ধন হয়ে গেছে! আপনার জন্য একটা আসন রাখা আছে।")
            return redirect("events:ticket", event.slug)
        messages.info(request, reg.get_status_display())
        return redirect(event.get_absolute_url())
    site = SiteSettings.get()
    return render(request, "events/register.html", {"event": event, "form": form, "site": site})


@login_required
@require_POST
def event_decline(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    services.decline(event, request.user)
    messages.info(request, "জানানোর জন্য ধন্যবাদ! এটার জন্য আর মনে করিয়ে দেব না।")
    return redirect(_safe_next(request, reverse("core:home")))


@login_required
@require_POST
def event_unregister(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    if reg and reg.is_active:
        services.cancel_registration(reg)
        messages.info(request, "আপনার নিবন্ধন বাতিল হয়েছে।")
    return redirect(event.get_absolute_url())


@login_required
def event_ticket(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    if not reg or not reg.is_active:
        return redirect(event.get_absolute_url())
    confirmed = reg.status == Registration.Status.CONFIRMED
    context = {
        "event": event,
        "reg": reg,
        "confirmed": confirmed,
        "qr": qr_svg(f"addakhana:ticket:{event.slug}:{reg.ticket_code}") if confirmed else "",
        "show_venue": can_see_venue(request.user, event, reg),
        "chief": event.contacts.first() or event.community.chief(),
    }
    return render(request, "events/ticket.html", context)


@login_required
def event_ics(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    data = build_ics(event, include_location=can_see_venue(request.user, event, reg))
    response = HttpResponse(data, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}.ics"'
    return response


def invite(request, token):
    """One-click link from email or SMS. Registers the person the link was sent to."""
    parsed = read_invite_token(token)
    if not parsed:
        raise Http404
    event_id, user_id = parsed
    event = Event.objects.filter(pk=event_id).first()
    member = User.objects.filter(pk=user_id, is_active=True).first()
    if not event or not member or not can_view(member, event):
        raise Http404
    questions = _questions_for(event)
    reg = registration_for(member, event)
    state = "closed"
    if reg and reg.is_active:
        state = "already"
    elif event.registration_open:
        if any(q.required for q in questions):
            state = "questions"
        else:
            try:
                reg = services.register(event, member, source="link")
                state = reg.status
            except (services.RegistrationClosed, services.EventFull):
                state = "full"
    return render(request, "events/invite_done.html", {"event": event, "member": member, "state": state, "reg": reg})


# --- registrations and check-in (coordinators and hosts) -------------------------------


def _answer_summary(event, regs):
    """Totals for choice questions (what hosts see for sensitive questions)."""
    summary = []
    for q in event.questions.all():
        if q.kind not in ("single", "multi", "yesno"):
            continue
        counts = {}
        for reg in regs:
            for answer in reg.answers.all():
                if answer.question_id == q.pk:
                    for part in answer.value.split(", "):
                        counts[part] = counts.get(part, 0) + 1
        summary.append({"question": q, "counts": sorted(counts.items(), key=lambda kv: -kv[1])})
    return summary


@login_required
def registrations(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    manager = can_manage(request.user, event)
    if not (manager or is_host(request.user, event)):
        raise PermissionDenied
    regs = list(
        event.registrations.exclude(status=Registration.Status.DECLINED)
        .select_related("user")
        .prefetch_related("answers")
        .order_by("status", "created_at")
    )
    questions = list(event.questions.all())
    for reg in regs:
        by_q = {a.question_id: a.value for a in reg.answers.all()}
        reg.answer_list = [
            ("—" if (q.sensitive and not manager) else by_q.get(q.pk, "")) for q in questions
        ]
        reg.masked_phone = mask_phone(reg.user.phone) if manager and reg.user.phone else ""
    counts = {row["status"]: row["n"] for row in event.registrations.values("status").annotate(n=Count("id"))}
    context = {
        "event": event,
        "regs": regs,
        "questions": questions,
        "manager": manager,
        "counts": counts,
        "summary": _answer_summary(event, regs),
        "claims": [r for r in regs if r.claimed_attendance and not r.attended],
    }
    return render(request, "events/registrations.html", context)


@login_required
def registrations_csv(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    audit(request.user, "registrations.export", event, event.community)
    questions = list(event.questions.all())
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}-registrations.csv"'
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(["নাম", "ব্যবহারকারী নাম", "অবস্থা", "নিবন্ধনের সময়", "উপস্থিত", "উইকিতে নাম", "ছবির সম্মতি", *[q.label for q in questions]])
    for reg in event.registrations.exclude(status=Registration.Status.DECLINED).select_related("user").prefetch_related("answers"):
        by_q = {a.question_id: a.value for a in reg.answers.all()}
        writer.writerow(
            [
                reg.user.name,
                reg.user.username,
                reg.get_status_display(),
                timezone.localtime(reg.created_at).strftime("%Y-%m-%d %H:%M"),
                "হ্যাঁ" if reg.attended else "",
                "হ্যাঁ" if reg.publish_name else "না",
                reg.photo_consent,
                *[by_q.get(q.pk, "") for q in questions],
            ]
        )
    return response


@login_required
@require_POST
def reveal_phone(request, slug, reg_id):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    reg = get_object_or_404(Registration, pk=reg_id, event=event)
    audit(request.user, "phone.reveal", reg.user, event.community, event=event.slug)
    phone = reg.user.phone
    pretty = f"0{phone[3:7]}-{phone[7:]}" if phone and len(phone) == 13 else phone
    return JsonResponse({"phone": pretty})


@login_required
@require_POST
def decide_registration(request, slug, reg_id):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    reg = get_object_or_404(Registration, pk=reg_id, event=event, status=Registration.Status.PENDING)
    services.decide_pending(reg, request.POST.get("decision") == "approve", request.user)
    return redirect("events:registrations", event.slug)


def _mark_attended(reg, by, attended=True):
    reg.attended = attended
    reg.checked_in_at = timezone.now() if attended else None
    reg.checked_in_by = by if attended else None
    if attended:
        reg.claimed_attendance = False
    reg.save(update_fields=["attended", "checked_in_at", "checked_in_by", "claimed_attendance", "updated_at"])


@login_required
def checkin(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_checkin(request.user, event):
        raise PermissionDenied
    regs = event.registrations.filter(status=Registration.Status.CONFIRMED).select_related("user").order_by("-attended", "user__display_name", "user__username")
    query = request.GET.get("q", "").strip()
    if query:
        regs = regs.filter(Q(user__username__icontains=query) | Q(user__display_name__icontains=query))
    total = event.registrations.filter(status=Registration.Status.CONFIRMED).count()
    present = event.registrations.filter(status=Registration.Status.CONFIRMED, attended=True).count()
    consent = event.registrations.filter(status=Registration.Status.CONFIRMED)
    context = {
        "event": event,
        "regs": regs,
        "query": query,
        "total": total,
        "present": present,
        "percent": round(present * 100 / total) if total else 0,
        "no_photo": consent.filter(photo_consent="no").count(),
        "ask_photo": consent.filter(photo_consent="ask").count(),
        "site": SiteSettings.get(),
    }
    return render(request, "events/checkin.html", context)


@login_required
@require_POST
def checkin_toggle(request, slug, reg_id):
    event = get_visible_event_or_404(request.user, slug)
    if not can_checkin(request.user, event):
        raise PermissionDenied
    reg = get_object_or_404(Registration, pk=reg_id, event=event, status=Registration.Status.CONFIRMED)
    _mark_attended(reg, request.user, not reg.attended)
    present = event.registrations.filter(status=Registration.Status.CONFIRMED, attended=True).count()
    if _wants_json(request):
        return JsonResponse(
            {
                "attended": reg.attended,
                "time": bangla.bn_time(reg.checked_in_at) if reg.checked_in_at else "",
                "present": present,
                "present_bn": bangla.bn_digits(present),
            }
        )
    return redirect("events:checkin", event.slug)


@login_required
@require_POST
def checkin_code(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_checkin(request.user, event):
        raise PermissionDenied
    raw = (request.POST.get("code") or "").strip()
    code = raw.split(":")[-1].split("-")[-1].upper()
    if raw.startswith("addakhana:ticket:") and raw.split(":")[2] != event.slug:
        reg = None
    else:
        reg = event.registrations.filter(ticket_code=code, status=Registration.Status.CONFIRMED).select_related("user").first()
    if reg:
        if not reg.attended:
            _mark_attended(reg, request.user, True)
        result = {"ok": True, "name": reg.user.name, "id": reg.pk, "consent": reg.photo_consent}
    else:
        result = {"ok": False}
    if _wants_json(request):
        return JsonResponse(result)
    if result["ok"]:
        messages.success(request, f"{result['name']}: উপস্থিত।")
    else:
        messages.error(request, "এই আয়োজনের কোনো নিমন্ত্রণপত্রের সঙ্গে কোডটা মিলল না।")
    return redirect("events:checkin", event.slug)


@login_required
@require_POST
def checkin_walkin(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_checkin(request.user, event):
        raise PermissionDenied
    name = normalize_username(request.POST.get("username", ""))
    member = User.objects.filter(username=name, is_active=True).first()
    if not member or not any(is_member(member, c) for c in event.organiser_communities()):
        messages.error(request, "শুধু সম্প্রদায়ের সদস্যদের চেক-ইন করা যায়। আগে সদস্য হিসেবে যোগ করুন।")
        return redirect("events:checkin", event.slug)
    reg, _ = Registration.objects.get_or_create(
        event=event, user=member, defaults={"status": Registration.Status.CONFIRMED, "source": "walkin", "photo_consent": member.photo_consent}
    )
    reg.status = Registration.Status.CONFIRMED
    reg.save(update_fields=["status"])
    _mark_attended(reg, request.user, True)
    audit(request.user, "checkin.walkin", reg, event.community)
    messages.success(request, f"{member.name}: উপস্থিত।")
    return redirect("events:checkin", event.slug)


@login_required
def photo_list(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not can_checkin(request.user, event):
        raise PermissionDenied
    regs = event.registrations.filter(status=Registration.Status.CONFIRMED, photo_consent__in=["no", "ask"]).select_related("user")
    return render(request, "events/photo_list.html", {"event": event, "regs": regs})


# --- after the event ----------------------------------------------------------------


@login_required
def event_notes(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    if event.start_at > timezone.now() or not can_write_notes(request.user, event, reg):
        raise PermissionDenied
    latest = event.note_revisions.first()
    form = NotesForm(request.POST or None, initial={"body": latest.body if latest else ""})
    if request.method == "POST" and form.is_valid():
        body = form.cleaned_data["body"].strip()
        if not latest or latest.body.strip() != body:
            NoteRevision.objects.create(event=event, author=request.user, body=body)
            audit(request.user, "notes.save", event, event.community)
        messages.success(request, "নোট সেভ হয়েছে। উইকিতে প্রকাশ করতে নিচের বোতাম ব্যবহার করুন।")
        return redirect("events:notes", event.slug)
    history = event.note_revisions.select_related("author")[:20]
    return render(request, "events/notes.html", {"event": event, "form": form, "history": history})


@login_required
@require_POST
def claim_attendance(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    reg = registration_for(request.user, event)
    if not reg or reg.status != Registration.Status.CONFIRMED or event.start_at > timezone.now():
        raise PermissionDenied
    reg.claimed_attendance = True
    reg.save(update_fields=["claimed_attendance"])
    messages.info(request, "ধন্যবাদ! সমন্বয়ক নিশ্চিত করলেই আপনার উপস্থিতি যোগ হবে।")
    return redirect(event.get_absolute_url())


@login_required
@require_POST
def confirm_claim(request, slug, reg_id):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    reg = get_object_or_404(Registration, pk=reg_id, event=event, claimed_attendance=True)
    if request.POST.get("decision") == "approve":
        _mark_attended(reg, request.user, True)
    else:
        reg.claimed_attendance = False
        reg.save(update_fields=["claimed_attendance"])
    return redirect("events:registrations", event.slug)


# --- host change requests --------------------------------------------------------------


@login_required
def change_request(request, slug):
    event = get_visible_event_or_404(request.user, slug)
    if not is_host(request.user, event) or event.status != Event.Status.PUBLISHED:
        raise PermissionDenied
    form = ChangeRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cr = ChangeRequest.objects.create(event=event, requested_by=request.user, changes=form.changes(), comment=form.cleaned_data["comment"])
        audit(request.user, "change_request.create", event, event.community)
        notify(
            "change_request",
            "coordinators",
            event=event,
            context={"proposer": request.user.name, "link": tool_url(reverse("events:change_request_decide", args=[event.slug, cr.pk]))},
        )
        messages.success(request, "অনুরোধ পাঠানো হয়েছে। সমন্বয়ক রাজি হলে পরিবর্তনটা হয়ে যাবে।")
        return redirect(event.get_absolute_url())
    return render(request, "events/change_request.html", {"event": event, "form": form})


@login_required
def change_request_decide(request, slug, pk):
    event = get_visible_event_or_404(request.user, slug)
    if not can_manage(request.user, event):
        raise PermissionDenied
    cr = get_object_or_404(ChangeRequest, pk=pk, event=event)
    if request.method == "POST" and cr.status == ChangeRequest.Status.PENDING:
        approve = request.POST.get("decision") == "approve"
        cr.status = ChangeRequest.Status.APPROVED if approve else ChangeRequest.Status.DECLINED
        cr.decided_by = request.user
        cr.decided_at = timezone.now()
        cr.save()
        audit(request.user, "change_request.decide", event, event.community, approve=approve)
        if cr.requested_by:
            notify(
                "proposal_decided",
                "user",
                event=event,
                user=cr.requested_by,
                message="আপনার চাওয়া পরিবর্তনে সমন্বয়ক রাজি হয়েছেন।" if approve else "আপনার চাওয়া পরিবর্তনটা এবার হচ্ছে না।",
            )
        if not approve:
            return redirect(event.get_absolute_url())
        changes = cr.changes
        if changes.get("cancel"):
            return redirect("events:cancel", event.slug)
        before = services.snapshot(event)
        from datetime import date as date_cls
        from datetime import time as time_cls

        from .forms import _aware

        start, end = timezone.localtime(event.start_at), timezone.localtime(event.end_at)
        day = date_cls.fromisoformat(changes["date"]) if changes.get("date") else start.date()
        start_t = time_cls.fromisoformat(changes["start_time"]) if changes.get("start_time") else start.time()
        end_t = time_cls.fromisoformat(changes["end_time"]) if changes.get("end_time") else end.time()
        event.start_at, event.end_at = _aware(day, start_t), _aware(day, end_t)
        for key in ("venue_name", "area", "address", "map_url"):
            if changes.get(key):
                setattr(event, key, changes[key])
        if changes.get("capacity"):
            event.capacity = changes["capacity"]
        event.save()
        if changes.get("capacity"):
            services.promote_waitlist(event)
        rev = services.record_changes(event, before, request.user)
        if rev and event.registrations.filter(status__in=Registration.ACTIVE).exists():
            return redirect("events:notify_change", event.slug, rev.pk)
        return redirect(event.get_absolute_url())
    return render(request, "events/change_request_decide.html", {"event": event, "cr": cr})


@login_required
def history(request):
    regs = (
        Registration.objects.filter(user=request.user, attended=True)
        .select_related("event", "event__community")
        .order_by("-event__start_at")
    )
    return render(request, "events/history.html", {"regs": regs})


def visible_upcoming(user):
    return (
        visible_events(user)
        .filter(status=Event.Status.PUBLISHED, end_at__gt=timezone.now())
        .select_related("community")
        .order_by("start_at")
    )
