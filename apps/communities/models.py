from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Community(models.Model):
    class Kind(models.TextChoices):
        REGIONAL = "regional", "আঞ্চলিক"
        LANGUAGE = "language", "ভাষাভিত্তিক"
        THEMATIC = "thematic", "বিষয়ভিত্তিক"

    class Status(models.TextChoices):
        APPROVED = "approved", "অনুমোদিত"
        PROPOSED = "proposed", "প্রস্তাবিত"
        INACTIVE = "inactive", "নিষ্ক্রিয়"

    name = models.CharField("নাম", max_length=120, unique=True, help_text="যেমন: ঢাকা উইকিমিডিয়া সম্প্রদায়")
    short_name = models.CharField("সংক্ষিপ্ত নাম", max_length=40, help_text="যেমন: ঢাকা")
    name_en = models.CharField("ইংরেজি নাম", max_length=120, blank=True)
    slug = models.SlugField(unique=True, allow_unicode=False)
    kind = models.CharField("ধরন", max_length=16, choices=Kind.choices, default=Kind.REGIONAL)
    status = models.CharField("অবস্থা", max_length=16, choices=Status.choices, default=Status.APPROVED)
    division = models.CharField("বিভাগ", max_length=40, blank=True)
    district = models.CharField("জেলা", max_length=40, blank=True)
    wiki_page = models.CharField("উইকি পাতা", max_length=200, blank=True)
    commons_category = models.CharField("কমন্স বিষয়শ্রেণী", max_length=200, blank=True)
    sms_monthly_quota = models.PositiveIntegerField("মাসিক SMS কোটা (সেগমেন্ট)", default=500)
    proposals_enabled = models.BooleanField("সদস্যরা আয়োজনের প্রস্তাব দিতে পারবেন", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["status", "name"]
        verbose_name = "সম্প্রদায়"
        verbose_name_plural = "সম্প্রদায়"

    def __str__(self):
        return self.name

    @property
    def is_active(self) -> bool:
        return self.status != self.Status.INACTIVE

    def chief(self):
        role = self.roles.filter(role=CommunityRole.Role.CHIEF).select_related("user").first()
        return role.user if role else None

    def coordinators(self):
        return [r.user for r in self.roles.select_related("user").order_by("role", "user__username")]

    def active_members(self):
        from apps.accounts.models import User

        return User.objects.filter(
            Q(memberships__community=self, memberships__status=Membership.Status.ACTIVE) | Q(community_roles__community=self),
            is_active=True,
        ).distinct()


class CommunityRole(models.Model):
    class Role(models.TextChoices):
        CHIEF = "chief", "প্রধান সমন্বয়ক"
        DEPUTY = "deputy", "সহ-সমন্বয়ক"

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name="roles")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="community_roles")
    role = models.CharField(max_length=8, choices=Role.choices)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["community", "user"], name="one_role_per_user_per_community"),
            models.UniqueConstraint(fields=["community"], condition=Q(role="chief"), name="one_chief_per_community"),
        ]

    def __str__(self):
        return f"{self.user} · {self.get_role_display()} · {self.community.short_name}"


class Membership(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "সক্রিয়"
        REMOVED = "removed", "বাদ দেওয়া হয়েছে"

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    added_at = models.DateTimeField(default=timezone.now)
    removed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    removed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["community", "user"], name="one_membership_per_user")]

    def __str__(self):
        return f"{self.user} @ {self.community.short_name}"


class JoinRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "অপেক্ষায়"
        APPROVED = "approved", "অনুমোদিত"
        DECLINED = "declined", "নাকচ"

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name="join_requests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="join_requests")
    message = models.TextField(blank=True, max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Ban(models.Model):
    """A global ban (community is empty) or a ban from one community. The reason is private."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bans")
    community = models.ForeignKey(Community, null=True, blank=True, on_delete=models.CASCADE, related_name="bans")
    reason = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def active(cls):
        now = timezone.now()
        return cls.objects.filter(Q(until__isnull=True) | Q(until__gt=now))
