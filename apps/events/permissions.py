"""Event visibility and roles. Anything not visible must 404 (never reveal that it exists)."""
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.communities.permissions import coordinator_community_ids, is_coordinator, member_community_ids

from .models import Event, Registration


def visible_events(user):
    if not user.is_authenticated:
        return Event.objects.none()
    if user.is_superadmin:
        return Event.objects.all()
    member_ids = member_community_ids(user)
    coord_ids = coordinator_community_ids(user)
    published = Q(status__in=Event.VISIBLE_STATUSES) & (
        Q(community_id__in=member_ids) | Q(co_organisers__in=member_ids) | Q(extra_invitees=user)
    )
    own_drafts = Q(status__in=[Event.Status.DRAFT, Event.Status.PROPOSED, Event.Status.REJECTED]) & (
        Q(community_id__in=coord_ids) | Q(proposed_by=user) | Q(created_by=user)
    )
    return Event.objects.filter(published | own_drafts).distinct()


def get_visible_event_or_404(user, slug) -> Event:
    event = get_object_or_404(Event.objects.select_related("community"), slug=slug)
    if not can_view(user, event):
        raise Http404
    return event


def can_view(user, event) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superadmin or can_manage(user, event):
        return True
    if event.status in Event.VISIBLE_STATUSES:
        ids = member_community_ids(user)
        if event.community_id in ids:
            return True
        if event.co_organisers.filter(pk__in=ids).exists():
            return True
        return event.extra_invitees.filter(pk=user.pk).exists()
    return user.pk in (event.proposed_by_id, event.created_by_id)


def can_manage(user, event) -> bool:
    """Coordinators of the owning community (and super admins)."""
    return user.is_authenticated and is_coordinator(user, event.community)


def is_host(user, event) -> bool:
    return user.is_authenticated and event.host_id == user.pk


def can_checkin(user, event) -> bool:
    return can_manage(user, event) or is_host(user, event)


def registration_for(user, event) -> Registration | None:
    if not user.is_authenticated:
        return None
    return Registration.objects.filter(event=event, user=user).first()


def can_see_venue(user, event, registration=None) -> bool:
    if can_checkin(user, event):
        return True
    if not event.venue_registrants_only:
        return can_view(user, event)
    return registration is not None and registration.status == Registration.Status.CONFIRMED


def can_write_notes(user, event, registration=None) -> bool:
    if can_checkin(user, event):
        return True
    return registration is not None and registration.attended
