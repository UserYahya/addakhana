from datetime import time
from decimal import Decimal

from django.conf import settings
from django.db import models

from .crypto import EncryptedTextField


def default_template_mapping():
    from apps.wikisync.mapping import DEFAULT_MAPPING

    return dict(DEFAULT_MAPPING)


class SiteSettings(models.Model):
    """Singleton with everything super admins configure in the UI."""

    class EmailProvider(models.TextChoices):
        CONSOLE = "console", "কনসোল (শুধু পরীক্ষার জন্য)"
        TOOLFORGE = "toolforge", "টুলফোর্জ মেইল রিলে"
        BREVO = "brevo", "ব্রেভো (Brevo)"

    class SmsProvider(models.TextChoices):
        OFF = "off", "বন্ধ"
        CONSOLE = "console", "কনসোল (শুধু পরীক্ষার জন্য)"
        MIM = "mim", "MiM SMS"

    tool_name = models.CharField(max_length=60, default="আড্ডাখানা")

    # Email
    email_provider = models.CharField(max_length=16, choices=EmailProvider.choices, default=EmailProvider.CONSOLE)
    email_from_address = models.EmailField(blank=True, help_text="Brevo-তে যাচাই করা ঠিকানা, যেমন events@example.org")
    email_from_name = models.CharField(max_length=80, default="আড্ডাখানা · উইকিমিডিয়া বাংলাদেশ")
    toolforge_smtp_host = models.CharField(max_length=120, default="mail.tools.wmcloud.org")
    toolforge_smtp_port = models.PositiveIntegerField(default=25)
    toolforge_from_address = models.EmailField(blank=True, help_text="যেমন tools.addakhana@toolforge.org")
    brevo_api_key = EncryptedTextField(blank=True, default="")
    transactional_fallback_to_toolforge = models.BooleanField(default=True)

    # SMS
    sms_provider = models.CharField(max_length=16, choices=SmsProvider.choices, default=SmsProvider.OFF)
    mim_username = models.CharField(max_length=120, blank=True, help_text="MiM প্যানেলে লগইনের ইমেইল")
    mim_api_key = EncryptedTextField(blank=True, default="")
    mim_sender_id = models.CharField(max_length=40, blank=True)
    sms_cost_per_segment = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.35"))
    sms_quiet_start = models.TimeField(default=time(21, 0))
    sms_quiet_end = models.TimeField(default=time(9, 0))
    sms_low_balance_threshold = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("200"))
    mim_whitelisted_ip = models.GenericIPAddressField(null=True, blank=True)

    # Feature switches for data that needs the Cloud Services exception (PLAN.md §17.2)
    feature_phone = models.BooleanField(default=False, verbose_name="ফোন নম্বর ও SMS")
    feature_phone_otp = models.BooleanField(default=False, verbose_name="ফোন নম্বর OTP দিয়ে যাচাই")
    feature_email_override = models.BooleanField(default=False, verbose_name="উইকির বাইরের ইমেইল ঠিকানা")
    feature_display_name = models.BooleanField(default=False, verbose_name="যে নামে দেখাবে")
    feature_photo_consent = models.BooleanField(default=False, verbose_name="ছবির সম্মতি")
    feature_questions = models.BooleanField(default=False, verbose_name="নিবন্ধনের প্রশ্ন")

    # Communities and events
    max_deputies = models.PositiveSmallIntegerField(default=4)
    reminder_hours = models.CharField(max_length=40, default="24,3", help_text="কমা দিয়ে আলাদা করা ঘণ্টা")
    nudge_days = models.PositiveSmallIntegerField(default=3)
    safety_contact_email = models.EmailField(blank=True)
    agreements_version = models.PositiveIntegerField(default=1)

    # Wiki
    wiki_namespace = models.CharField(max_length=40, default="কার্যক্রম")
    upcoming_category = models.CharField(max_length=120, default="আসন্ন/চলমান কার্যক্রম")
    notes_heading = models.CharField(max_length=60, default="সভার নোট")
    edit_summary_prefix = models.CharField(max_length=80, default="আড্ডাখানা থেকে")
    template_mapping = models.JSONField(default=default_template_mapping, blank=True)

    # Retention (days)
    retention_sensitive_days = models.PositiveIntegerField(default=30)
    retention_answers_days = models.PositiveIntegerField(default=180)
    retention_logs_days = models.PositiveIntegerField(default=90)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "সাইট সেটিংস"

    def __str__(self):
        return "সাইট সেটিংস"

    @classmethod
    def get(cls) -> "SiteSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def mapping(self) -> dict:
        from apps.wikisync.mapping import DEFAULT_MAPPING

        merged = dict(DEFAULT_MAPPING)
        merged.update(self.template_mapping or {})
        return merged

    def reminder_hours_list(self) -> list[int]:
        out = []
        for part in (self.reminder_hours or "").split(","):
            part = part.strip()
            if part.isdigit():
                out.append(int(part))
        return sorted(set(out), reverse=True)


class AuditLog(models.Model):
    """Append-only record of who did what. No IP addresses (Toolforge hides them)."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    community_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"


class TechLog(models.Model):
    level = models.CharField(max_length=10, db_index=True)
    logger = models.CharField(max_length=80, db_index=True)
    message = models.TextField()
    path = models.CharField(max_length=300, blank=True)
    user_id = models.BigIntegerField(null=True, blank=True)
    request_id = models.CharField(max_length=16, blank=True, db_index=True)
    context = models.JSONField(default=dict, blank=True)
    exc_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class Heartbeat(models.Model):
    """Last run of each periodic task, shown on the health page."""

    name = models.CharField(max_length=60, unique=True)
    last_at = models.DateTimeField()
    info = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.name
