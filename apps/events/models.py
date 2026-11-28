import secrets
import string

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.crypto import EncryptedTextField

_SLUG_ALPHABET = string.ascii_lowercase + string.digits


def random_slug() -> str:
    return "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(8))


def random_ticket() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


class Venue(models.Model):
    community = models.ForeignKey("communities.Community", on_delete=models.CASCADE, related_name="venues")
    name = models.CharField("ভেন্যুর নাম", max_length=200)
    area = models.CharField("এলাকা", max_length=120, blank=True)
    address = EncryptedTextField("পূর্ণ ঠিকানা", blank=True, default="")
    district = models.CharField("জেলা", max_length=40, blank=True)
    division = models.CharField("বিভাগ", max_length=40, blank=True)
    map_url = EncryptedTextField("মানচিত্রের লিংক", blank=True, default="")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.area})" if self.area else self.name


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "খসড়া"
        PROPOSED = "proposed", "প্রস্তাবিত"
        PUBLISHED = "published", "প্রকাশিত"
        CANCELLED = "cancelled", "বাতিল"
        CONCLUDED = "concluded", "শেষ হয়েছে"
        FINALISED = "finalised", "শেষ, উইকিও হালনাগাদ"
        REJECTED = "rejected", "নাকচ"

    class Kind(models.TextChoices):
        MEETUP = "মিটআপ", "মিটআপ"
        ADDA = "আড্ডা", "আড্ডা"
        GATHERING = "সমাবেশ", "সমাবেশ"
        PHOTOWALK = "ফটোওয়াক", "ফটোওয়াক"
        WORKSHOP = "কর্মশালা", "কর্মশালা"
        CONTEST = "প্রতিযোগিতা", "প্রতিযোগিতা"
        OTHER = "অন্যান্য", "অন্যান্য"

    class Mode(models.TextChoices):
        OFFLINE = "অফলাইন", "অফলাইন"
        ONLINE = "অনলাইন", "অনলাইন"
        HYBRID = "অনলাইন ও অফলাইন", "অনলাইন ও অফলাইন"

    VISIBLE_STATUSES = (Status.PUBLISHED, Status.CANCELLED, Status.CONCLUDED, Status.FINALISED)
    ENDED_STATUSES = (Status.CONCLUDED, Status.FINALISED)

    slug = models.SlugField(max_length=16, unique=True, default=random_slug)
    community = models.ForeignKey("communities.Community", on_delete=models.PROTECT, related_name="events", verbose_name="আয়োজক সম্প্রদায়")
    co_organisers = models.ManyToManyField("communities.Community", blank=True, related_name="co_events", verbose_name="সহ-আয়োজক সম্প্রদায়")
    extra_invitees = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="invited_events")

    kind = models.CharField("ধরন", max_length=20, choices=Kind.choices, default=Kind.MEETUP)
    mode = models.CharField("কীভাবে হবে", max_length=24, choices=Mode.choices, default=Mode.OFFLINE)
    title = models.CharField("শিরোনাম", max_length=200)
    subtitle = models.CharField("উপশিরোনাম", max_length=200, blank=True)
    partner = models.CharField("সহযোগী", max_length=200, blank=True)
    intro = models.TextField("পরিচিতি", blank=True)
    agenda = models.TextField("আলোচ্য বিষয়", blank=True, help_text="প্রতি লাইনে একটা বিষয়")

    start_at = models.DateTimeField("শুরু")
    end_at = models.DateTimeField("শেষ")

    venue = models.ForeignKey(Venue, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    venue_name = models.CharField("ভেন্যু", max_length=200, blank=True)
    area = models.CharField("এলাকা", max_length=120, blank=True)
    address = EncryptedTextField("পুরো ঠিকানা আর কীভাবে আসবেন", blank=True, default="")
    map_url = EncryptedTextField("গুগল ম্যাপের লিংক", blank=True, default="")
    district = models.CharField("জেলা", max_length=40, blank=True)
    division = models.CharField("বিভাগ", max_length=40, blank=True)
    online_details = EncryptedTextField("অনলাইনে যোগ দেওয়ার তথ্য", blank=True, default="")

    capacity = models.PositiveIntegerField("আসন", null=True, blank=True)
    waitlist = models.BooleanField("আসন ভরে গেলে অপেক্ষার তালিকা চালু থাকবে", default=True)
    registration_closes_at = models.DateTimeField("নিবন্ধন বন্ধ হবে", null=True, blank=True)
    approval_required = models.BooleanField("নিবন্ধনের পর সমন্বয়ক অনুমোদন দেবেন", default=False)
    venue_registrants_only = models.BooleanField("জায়গাটা শুধু নিবন্ধিতরাই দেখবেন", default=True)
    show_attendees = models.BooleanField("নিবন্ধিতরা দেখতে পাবেন আর কারা আসছেন", default=True)

    contacts = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="contact_for_events", verbose_name="যোগাযোগের ব্যক্তি")
    facebook_event_id = models.CharField("ফেসবুক ইভেন্ট পাতার আইডি", max_length=40, blank=True)
    hashtag = models.CharField("হ্যাশট্যাগ", max_length=60, blank=True, default="#WikimediaBD")
    commons_category = models.CharField("কমন্স বিষয়শ্রেণী", max_length=200, blank=True)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="proposed_events")
    host = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="hosted_events")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)
    concluded_at = models.DateTimeField(null=True, blank=True)

    wiki_title = models.CharField("উইকি পাতার নাম", max_length=255, blank=True)
    wiki_created = models.BooleanField(default=False)
    wiki_completed_at = models.DateTimeField(null=True, blank=True)
    wiki_last_revid = models.BigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["start_at"]
        verbose_name = "আয়োজন"
        verbose_name_plural = "আয়োজন"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("events:detail", args=[self.slug])

    # --- derived state -------------------------------------------------
    @property
    def is_upcoming(self) -> bool:
        return self.status == self.Status.PUBLISHED and self.start_at > timezone.now()

    @property
    def is_ongoing(self) -> bool:
        now = timezone.now()
        return self.status == self.Status.PUBLISHED and self.start_at <= now < self.end_at

    @property
    def has_ended(self) -> bool:
        return self.status in self.ENDED_STATUSES or (self.status == self.Status.PUBLISHED and self.end_at <= timezone.now())

    @property
    def is_offline(self) -> bool:
        return self.mode != self.Mode.ONLINE

    @property
    def agenda_items(self) -> list[str]:
        return [line.strip(" #*-\t") for line in (self.agenda or "").splitlines() if line.strip(" #*-\t")]

    @property
    def confirmed_count(self) -> int:
        return self.registrations.filter(status=Registration.Status.CONFIRMED).count()

    @property
    def seats_left(self):
        if not self.capacity:
            return None
        return max(self.capacity - self.confirmed_count, 0)

    @property
    def registration_open(self) -> bool:
        now = timezone.now()
        if self.status != self.Status.PUBLISHED or self.start_at <= now:
            return False
        return not (self.registration_closes_at and self.registration_closes_at <= now)

    @property
    def venue_display(self) -> str:
        parts = [p for p in [self.venue_name, self.area, self.district] if p]
        return ", ".join(parts)

    def organiser_communities(self):
        return [self.community, *self.co_organisers.all()]

    def suggested_wiki_title(self) -> str:
        from apps.core.models import SiteSettings

        return f"{SiteSettings.get().wiki_namespace}:{self.title}"


class EventQuestion(models.Model):
    class Kind(models.TextChoices):
        TEXT = "text", "ছোট উত্তর"
        PARAGRAPH = "paragraph", "বড় উত্তর"
        SINGLE = "single", "একটি বেছে নিন"
        MULTI = "multi", "একাধিক বেছে নিন"
        YESNO = "yesno", "হ্যাঁ / না"
        NUMBER = "number", "সংখ্যা"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="questions")
    order = models.PositiveSmallIntegerField(default=0)
    kind = models.CharField("ধরন", max_length=12, choices=Kind.choices, default=Kind.TEXT)
    label = models.CharField("প্রশ্ন", max_length=200)
    help_text = models.CharField("ব্যাখ্যা", max_length=300, blank=True)
    options = models.JSONField(default=list, blank=True)
    required = models.BooleanField("উত্তর দিতেই হবে", default=False)
    sensitive = models.BooleanField("ব্যক্তিগত/স্পর্শকাতর (যেমন খাবারের পছন্দ)", default=False)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return self.label


QUESTION_PRESETS = {
    "diet": {
        "label": "খাবারের পছন্দ",
        "kind": EventQuestion.Kind.SINGLE,
        "options": ["সাধারণ", "নিরামিষ", "অন্য কিছু (আয়োজককে জানাব)"],
        "sensitive": True,
        "required": True,
    },
    "first_time": {"label": "এটাই কি আপনার প্রথম আড্ডা?", "kind": EventQuestion.Kind.YESNO, "options": [], "sensitive": False, "required": False},
    "tshirt": {"label": "টি-শার্টের মাপ", "kind": EventQuestion.Kind.SINGLE, "options": ["S", "M", "L", "XL", "XXL"], "sensitive": False, "required": False},
    "travel": {"label": "আসা-যাওয়ায় কোনো সাহায্য লাগবে?", "kind": EventQuestion.Kind.YESNO, "options": [], "sensitive": False, "required": False},
    "access": {"label": "চলাফেরায় বা অন্য কোনো বিশেষ সুবিধা লাগবে?", "kind": EventQuestion.Kind.PARAGRAPH, "options": [], "sensitive": True, "required": False},
    "camera": {"label": "নিজের ক্যামেরা আনবেন?", "kind": EventQuestion.Kind.YESNO, "options": [], "sensitive": False, "required": False},
}
PRESET_CHOICES = [(key, value["label"]) for key, value in QUESTION_PRESETS.items()]


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "নিবন্ধিত"
        WAITLISTED = "waitlisted", "অপেক্ষার তালিকায়"
        PENDING = "pending", "অনুমোদনের অপেক্ষায়"
        DECLINED = "declined", "আসতে পারছেন না"
        CANCELLED = "cancelled", "বাতিল করেছেন"
        REJECTED = "rejected", "অনুমোদন পাননি"
        REMOVED = "removed", "বাদ দেওয়া হয়েছে"

    ACTIVE = (Status.CONFIRMED, Status.WAITLISTED, Status.PENDING)

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=12, choices=Status.choices, db_index=True)
    ticket_code = models.CharField(max_length=12, default=random_ticket, db_index=True)
    photo_consent = models.CharField(max_length=8, blank=True)
    publish_name = models.BooleanField(default=True)
    source = models.CharField(max_length=16, default="web")
    attended = models.BooleanField(default=False)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    claimed_attendance = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["event", "user"], name="one_registration_per_event")]

    def __str__(self):
        return f"{self.user} → {self.event}"

    @property
    def is_active(self) -> bool:
        return self.status in self.ACTIVE

    @property
    def ticket_label(self) -> str:
        return f"{self.event.community.slug[:3].upper()}-{timezone.localtime(self.event.start_at):%m%d}-{self.ticket_code}"


class Answer(models.Model):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(EventQuestion, on_delete=models.CASCADE, related_name="answers")
    value = EncryptedTextField(blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["registration", "question"], name="one_answer_per_question")]


class EventRevision(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="revisions")
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    changes = models.JSONField(default=dict)
    notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class NoteRevision(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="note_revisions")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    body = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class EventReview(models.Model):
    class Decision(models.TextChoices):
        APPROVE = "approve", "অনুমোদিত"
        CHANGES = "changes", "পরিবর্তনের অনুরোধ"
        REJECT = "reject", "নাকচ"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ChangeRequest(models.Model):
    """A host's request to change date, time, venue or capacity, or to cancel."""

    class Status(models.TextChoices):
        PENDING = "pending", "অপেক্ষায়"
        APPROVED = "approved", "অনুমোদিত"
        DECLINED = "declined", "নাকচ"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="change_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    changes = models.JSONField(default=dict)
    comment = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ConcernReport(models.Model):
    """'Report a concern': visible to super admins only."""

    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    message = EncryptedTextField()
    handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
