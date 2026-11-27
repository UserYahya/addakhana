"""Who belongs where. Every visibility rule in the tool goes through these helpers."""
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from .models import Ban, Community, CommunityRole, Membership


def _cache(user) -> dict:
    cache = getattr(user, "_ak_perm_cache", None)
    if cache is None:
        cache = {}
        user._ak_perm_cache = cache
    return cache


def coordinator_roles(user) -> dict[int, str]:
    """{community_id: 'chief'|'deputy'} for active communities."""
    if not user.is_authenticated:
        return {}
    cache = _cache(user)
    if "roles" not in cache:
        cache["roles"] = dict(
            CommunityRole.objects.filter(user=user)
            .exclude(community__status=Community.Status.INACTIVE)
            .values_list("community_id", "role")
        )
    return cache["roles"]


def banned_community_ids(user) -> set[int]:
    if not user.is_authenticated:
        return set()
    cache = _cache(user)
    if "bans" not in cache:
        cache["bans"] = set(Ban.active().filter(user=user, community__isnull=False).values_list("community_id", flat=True))
    return cache["bans"]


def is_globally_banned(user) -> bool:
    return user.is_authenticated and Ban.active().filter(user=user, community__isnull=True).exists()


def member_community_ids(user) -> set[int]:
    """Communities whose events this user may see (members and coordinators)."""
    if not user.is_authenticated:
        return set()
    cache = _cache(user)
    if "members" not in cache:
        ids = set(
            Membership.objects.filter(user=user, status=Membership.Status.ACTIVE)
            .exclude(community__status=Community.Status.INACTIVE)
            .values_list("community_id", flat=True)
        )
        ids |= set(coordinator_roles(user).keys())
        cache["members"] = ids - banned_community_ids(user)
    return cache["members"]


def coordinator_community_ids(user) -> set[int]:
    return set(coordinator_roles(user).keys())


def is_coordinator(user, community) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superadmin:
        return True
    return getattr(community, "pk", community) in coordinator_roles(user)


def is_chief(user, community) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superadmin:
        return True
    return coordinator_roles(user).get(getattr(community, "pk", community)) == CommunityRole.Role.CHIEF


def is_member(user, community) -> bool:
    if not user.is_authenticated:
        return False
    return user.is_superadmin or getattr(community, "pk", community) in member_community_ids(user)


def clear_cache(user):
    if hasattr(user, "_ak_perm_cache"):
        del user._ak_perm_cache


def superadmin_required(view):
    """Super admins only, with a recent login for sensitive pages."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not user.is_superadmin:
            raise PermissionDenied
        last = user.last_login
        if last and (timezone.now() - last).total_seconds() > settings.SUPERADMIN_RECENT_LOGIN_SECONDS:
            from django.contrib import messages
            from django.contrib.auth import logout

            logout(request)
            messages.info(request, "নিরাপত্তার জন্য একবার আবার লগইন করে নিন।")
            return redirect_to_login(request.get_full_path())
        return view(request, *args, **kwargs)

    return wrapper
