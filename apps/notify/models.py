from django.conf import settings
from django.db import models


class MessageTemplate(models.Model):
    """Optional super-admin override of a built-in message (see notify/messages.py)."""

    key = models.CharField(max_length=40)
    channel = models.CharField(max_length=8, choices=[("email", "ইমেইল"), ("sms", "SMS")])
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["key", "channel"], name="one_template_per_key_channel")]

    def __str__(self):
        return f"{self.key} · {self.channel}"


class Notification(models.Model):
    class Audience(models.TextChoices):
        MEMBERS = "members", "আয়োজক সম্প্রদায়ের সব সদস্য"
        UNANSWERED = "unanswered", "যাঁরা এখনো উত্তর দেননি"
        REGISTRANTS = "registrants", "নিবন্ধিত ও অপেক্ষার তালিকায় থাকা"
        CONFIRMED = "confirmed", "শুধু নিবন্ধিত"
        COORDINATORS = "coordinators", "সম্প্রদায়ের সমন্বয়কেরা"
        USER = "user", "একজন ব্যবহারকারী"

    class Status(models.TextChoices):
        QUEUED = "queued", "অপেক্ষায়"
        SENDING = "sending", "পাঠানো হচ্ছে"
        DONE = "done", "পাঠানো হয়েছে"
        DEFERRED = "deferred", "সকালে পাঠানো হবে"
        FAILED = "failed", "ব্যর্থ"

    event = models.ForeignKey("events.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    community = models.ForeignKey("communities.Community", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=30)
    audience = models.CharField(max_length=16, choices=Audience.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    send_email = models.BooleanField(default=True)
    send_sms = models.BooleanField(default=False)
    transactional = models.BooleanField(default=True)
    personal_links = models.BooleanField(default=False)
    subject = models.CharField(max_length=200, blank=True)
    email_body = models.TextField(blank=True)
    sms_body = models.TextField(blank=True)
    context = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.kind} · {self.created_at:%Y-%m-%d %H:%M}"

    def counts(self) -> dict:
        out = {}
        for row in self.deliveries.values("channel", "status").annotate(n=models.Count("id")):
            out.setdefault(row["channel"], {})[row["status"]] = row["n"]
        return out


class Delivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "অপেক্ষায়"
        SENT = "sent", "পাঠানো হয়েছে"
        DELIVERED = "delivered", "পৌঁছেছে"
        FAILED = "failed", "ব্যর্থ"
        SKIPPED = "skipped", "বাদ (তথ্য নেই বা বন্ধ)"
        BLOCKED = "blocked", "কোটা শেষ"

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    channel = models.CharField(max_length=8)
    recipient_masked = models.CharField(max_length=80, blank=True)
    provider = models.CharField(max_length=16, blank=True)
    provider_id = models.CharField(max_length=120, blank=True, db_index=True)
    segments = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error = models.CharField(max_length=300, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["notification", "user", "channel"], name="one_delivery_per_channel")]


class SmsUsage(models.Model):
    community = models.ForeignKey("communities.Community", null=True, blank=True, on_delete=models.CASCADE, related_name="sms_usage")
    month = models.CharField(max_length=7)  # YYYY-MM
    segments = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["community", "month"], name="one_usage_row_per_month")]


class OtpCode(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    code_hash = models.CharField(max_length=64)
    phone = models.CharField(max_length=16)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
