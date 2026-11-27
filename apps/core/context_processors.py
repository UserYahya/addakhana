from django.conf import settings

from .models import SiteSettings


def site(request):
    user = getattr(request, "user", None)
    context = {"site": SiteSettings.get(), "nav": {}, "source_url": settings.SOURCE_URL}
    if user is None or not user.is_authenticated:
        return context
    from apps.communities.permissions import coordinator_community_ids
    from apps.events.models import ChangeRequest, Event

    coord_ids = coordinator_community_ids(user)
    if coord_ids or user.is_superadmin:
        events = Event.objects.all() if user.is_superadmin else Event.objects.filter(community_id__in=coord_ids)
        context["nav"] = {
            "coordinator": True,
            "proposals": events.filter(status=Event.Status.PROPOSED).count(),
            "wiki_pending": events.filter(status=Event.Status.CONCLUDED).count(),
            "change_requests": ChangeRequest.objects.filter(event__in=events, status=ChangeRequest.Status.PENDING).count(),
        }
    return context
