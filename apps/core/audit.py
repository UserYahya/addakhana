from .models import AuditLog


def audit(actor, action: str, target=None, community=None, **data) -> AuditLog:
    """Record an action. `target` may be a model instance; `community` an instance or id."""
    target_type = target_id = ""
    if target is not None:
        target_type = target._meta.model_name
        target_id = str(target.pk)
    community_id = getattr(community, "pk", community)
    return AuditLog.objects.create(
        actor=actor if (actor is not None and getattr(actor, "is_authenticated", False)) else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        community_id=community_id,
        data=data,
    )
