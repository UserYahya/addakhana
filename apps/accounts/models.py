from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from apps.core.crypto import EncryptedTextField


def normalize_username(name: str) -> str:
    """MediaWiki-style: underscores become spaces, first letter upper-cased."""
    name = " ".join((name or "").replace("_", " ").split())
    if name.lower().startswith("user:"):
        name = name[5:].strip()
    if name.startswith("ব্যবহারকারী:"):
        name = name[len("ব্যবহারকারী:"):].strip()
    return name[:1].upper() + name[1:] if name else name


class User(AbstractUser):
    class PhotoConsent(models.TextChoices):
        YES = "yes", "ছবি তোলা যাবে"
        NO = "no", "আমার ছবি তোলা যাবে না"
        ASK = "ask", "ছবির আগে জিজ্ঞেস করুন"

    # Wiki usernames may contain spaces and any script, so no validators here.
    username = models.CharField("ব্যবহারকারী নাম", max_length=255, unique=True)
    central_id = models.BigIntegerField(unique=True, null=True, blank=True)

    display_name = models.CharField("যে নামে দেখাবে", max_length=120, blank=True)
    wiki_email = models.EmailField("উইকি অ্যাকাউন্টের ইমেইল", blank=True)
    email_override = EncryptedTextField(blank=True, default="")
    email_override_verified = models.BooleanField(default=False)
    email_bounced = models.BooleanField(default=False)
    phone = EncryptedTextField(blank=True, default="")
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    photo_consent = models.CharField(max_length=8, choices=PhotoConsent.choices, blank=True)

    # Profile photo: a file on Wikimedia Commons, shown from a small Commons thumbnail.
    avatar_file = models.CharField("কমন্সের ছবি", max_length=255, blank=True)
    avatar_url = models.URLField(max_length=500, blank=True)
    avatar_ratio = models.FloatField(default=1.0)
    avatar_x = models.PositiveSmallIntegerField(default=50)
    avatar_y = models.PositiveSmallIntegerField(default=50)
    avatar_zoom = models.PositiveSmallIntegerField(default=100)

    notify_new_email = models.BooleanField("নতুন আয়োজনের ইমেইল", default=True)
    notify_new_sms = models.BooleanField("নতুন আয়োজনের SMS", default=False)
    notify_updates_email = models.BooleanField("নিবন্ধিত আয়োজনের হালনাগাদ ইমেইলে", default=True)
    notify_updates_sms = models.BooleanField("নিবন্ধিত আয়োজনের হালনাগাদ SMS-এ", default=True)

    agreements_version = models.PositiveIntegerField(default=0)
    agreements_accepted_at = models.DateTimeField(null=True, blank=True)

    # Account checks from the global account (meta=globaluserinfo)
    global_editcount = models.IntegerField(null=True, blank=True)
    global_registration = models.DateTimeField(null=True, blank=True)
    home_wiki = models.CharField(max_length=60, blank=True)
    locked = models.BooleanField(default=False)
    account_checked_at = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    class Meta:
        verbose_name = "ব্যবহারকারী"
        verbose_name_plural = "ব্যবহারকারী"

    def __str__(self):
        return self.username

    @property
    def name(self) -> str:
        return self.display_name or self.username

    @property
    def initials(self) -> str:
        name = self.name.strip()
        if not name:
            return "?"
        first = name[0]
        # Keep a following Bangla vowel sign or hasanta so the glyph renders properly.
        if len(name) > 1 and "া" <= name[1] <= "্":
            first += name[1]
        return first.upper()

    @property
    def avatar_page(self) -> str:
        from .commons import page_url

        return page_url(self.avatar_file) if self.avatar_file else ""

    def clear_avatar(self):
        self.avatar_file = self.avatar_url = ""
        self.avatar_ratio, self.avatar_x, self.avatar_y, self.avatar_zoom = 1.0, 50, 50, 100

    @property
    def contact_email(self) -> str:
        if self.email_override and self.email_override_verified:
            return self.email_override
        return self.wiki_email

    @property
    def has_logged_in(self) -> bool:
        return self.last_login is not None

    @property
    def is_superadmin(self) -> bool:
        return self.is_superuser and self.is_active

    @property
    def masked_phone(self) -> str:
        from apps.notify.sms import mask_phone

        return mask_phone(self.phone) if self.phone else ""
