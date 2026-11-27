from django.conf import settings
from django.db import models


class WikiEdit(models.Model):
    """Every edit published from the tool, made from the publishing person's own account."""

    class Kind(models.TextChoices):
        CREATE = "create", "পাতা তৈরি"
        COMPLETE = "complete", "আয়োজন-পরবর্তী তথ্য"
        NOTES = "notes", "সভার নোট"

    class Status(models.TextChoices):
        PUBLISHED = "published", "প্রকাশিত"
        FAILED = "failed", "ব্যর্থ"
        CONFLICT = "conflict", "পাতা এর মধ্যে বদলেছে"

    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="wiki_edits")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=255)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    base_revid = models.BigIntegerField(null=True, blank=True)
    new_revid = models.BigIntegerField(null=True, blank=True)
    summary = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    error = models.CharField(max_length=500, blank=True)
    diff_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
