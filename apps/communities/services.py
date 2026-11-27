from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, normalize_username
from apps.accounts.wikimedia import AccountCheck, apply_check_to_user, global_user_info
from apps.core.audit import audit

from .models import Membership
from .permissions import clear_cache


def check_usernames(community, raw: str, limit: int = 100) -> list[AccountCheck]:
    names = []
    for line in raw.replace(",", "\n").splitlines():
        name = normalize_username(line)
        if name and name not in names:
            names.append(name)
    checks = []
    for name in names[:limit]:
        check = global_user_info(username=name)
        if check.exists:
            check.already_member = Membership.objects.filter(
                community=community, user__central_id=check.central_id, status=Membership.Status.ACTIVE
            ).exists()
        checks.append(check)
    return checks


def user_for_check(check: AccountCheck) -> User:
    """Find or create the local user for a global account (matched by central ID, so renames are fine)."""
    user = User.objects.filter(central_id=check.central_id).first() or User.objects.filter(username=check.username).first()
    if user is None:
        user = User(username=check.username, central_id=check.central_id)
        user.set_unusable_password()
    user.central_id = check.central_id
    if user.username != check.username and not User.objects.filter(username=check.username).exclude(pk=user.pk).exists():
        user.username = check.username
    apply_check_to_user(user, check)
    user.save()
    return user


@transaction.atomic
def add_member(community, user, by, note: str = "") -> Membership:
    membership, created = Membership.objects.get_or_create(community=community, user=user, defaults={"added_by": by, "note": note})
    if not created and membership.status != Membership.Status.ACTIVE:
        membership.status = Membership.Status.ACTIVE
        membership.added_by = by
        membership.added_at = timezone.now()
        membership.removed_by = None
        membership.removed_at = None
        membership.save()
    audit(by, "member.add", user, community)
    clear_cache(user)
    return membership


@transaction.atomic
def remove_member(community, user, by, cancel_future=True) -> int:
    from apps.events.models import Event, Registration

    Membership.objects.filter(community=community, user=user).update(
        status=Membership.Status.REMOVED, removed_by=by, removed_at=timezone.now()
    )
    cancelled = 0
    if cancel_future:
        cancelled = Registration.objects.filter(
            user=user,
            event__community=community,
            event__start_at__gt=timezone.now(),
            event__status=Event.Status.PUBLISHED,
            status__in=Registration.ACTIVE,
        ).update(status=Registration.Status.REMOVED)
    audit(by, "member.remove", user, community, cancelled=cancelled)
    clear_cache(user)
    return cancelled
