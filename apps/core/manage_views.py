"""Super admin pages: settings, technical logs, audit log, health, users and concerns."""
import httpx
from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.models import User, normalize_username
from apps.communities.models import Ban, Community
from apps.communities.permissions import superadmin_required
from apps.events.models import ConcernReport
from apps.notify.models import Delivery, Notification
from apps.notify.providers import BrevoEmail, send_email, sms_provider

from .audit import audit
from .models import AuditLog, Heartbeat, SiteSettings, TechLog

SECRET_FIELDS = ("brevo_api_key", "mim_api_key")


class SettingsForm(forms.ModelForm):
    brevo_api_key = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False), label="Brevo API key")
    mim_api_key = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False), label="MiM API key")

    class Meta:
        model = SiteSettings
        exclude = ["template_mapping", "updated_at"]
        widgets = {
            "sms_quiet_start": forms.TimeInput(attrs={"type": "time"}),
            "sms_quiet_end": forms.TimeInput(attrs={"type": "time"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in SECRET_FIELDS:
            stored = getattr(self.instance, name)
            self.fields[name].help_text = "সংরক্ষিত আছে; বদলাতে নতুনটি লিখুন" if stored else "এখনো দেওয়া হয়নি"

    def save(self, commit=True):
        obj = super().save(commit=False)
        stored = SiteSettings.objects.get(pk=obj.pk)
        for name in SECRET_FIELDS:
            # Secrets are write-only: an empty field keeps the stored value.
            setattr(obj, name, self.cleaned_data.get(name) or getattr(stored, name))
        if commit:
            obj.save()
        return obj


class MappingForm(forms.Form):
    mapping = forms.JSONField(label="টেমপ্লেট প্যারামিটারের নাম (JSON)", widget=forms.Textarea(attrs={"rows": 14, "class": "ak-mono"}))


SETTINGS_SECTIONS = [
    ("সাধারণ", ["tool_name", "safety_contact_email", "agreements_version", "max_deputies", "reminder_hours", "nudge_days"]),
    (
        "ব্যক্তিগত তথ্যের সুইচ (Cloud Services-এর অনুমতির পর চালু করুন)",
        ["feature_phone", "feature_phone_otp", "feature_email_override", "feature_display_name", "feature_photo_consent", "feature_questions"],
    ),
    (
        "ইমেইল",
        ["email_provider", "email_from_name", "email_from_address", "brevo_api_key", "toolforge_from_address", "toolforge_smtp_host", "toolforge_smtp_port", "transactional_fallback_to_toolforge"],
    ),
    (
        "SMS",
        ["sms_provider", "mim_username", "mim_api_key", "mim_sender_id", "sms_cost_per_segment", "sms_quiet_start", "sms_quiet_end", "sms_low_balance_threshold", "mim_whitelisted_ip"],
    ),
    ("উইকি", ["wiki_namespace", "upcoming_category", "notes_heading", "edit_summary_prefix"]),
    ("তথ্য কত দিন রাখা হবে (দিন)", ["retention_sensitive_days", "retention_answers_days", "retention_logs_days"]),
]


@superadmin_required
def settings_view(request):
    site = SiteSettings.get()
    form = SettingsForm(request.POST or None, instance=site)
    mapping_form = MappingForm(request.POST or None if request.POST.get("form") == "mapping" else None, initial={"mapping": site.mapping()})
    if request.method == "POST":
        if request.POST.get("form") == "mapping" and mapping_form.is_valid():
            site.template_mapping = mapping_form.cleaned_data["mapping"]
            site.save(update_fields=["template_mapping"])
            audit(request.user, "settings.mapping")
            messages.success(request, "টেমপ্লেটের নাম সেভ হয়েছে।")
            return redirect("manage:settings")
        if request.POST.get("form") != "mapping" and form.is_valid():
            form.save()
            audit(request.user, "settings.update", fields=sorted(form.changed_data))
            messages.success(request, "সেটিংস সেভ হয়েছে।")
            return redirect("manage:settings")
    sections = [(title, [form[name] for name in names if name in form.fields]) for title, names in SETTINGS_SECTIONS]
    return render(request, "manage/settings.html", {"form": form, "sections": sections, "mapping_form": mapping_form})


@superadmin_required
def logs_view(request):
    qs = TechLog.objects.all()
    level = request.GET.get("level", "")
    logger_name = request.GET.get("logger", "")
    query = request.GET.get("q", "").strip()
    rid = request.GET.get("request_id", "").strip()
    if level:
        qs = qs.filter(level=level)
    if logger_name:
        qs = qs.filter(logger__icontains=logger_name)
    if query:
        qs = qs.filter(Q(message__icontains=query) | Q(path__icontains=query) | Q(exc_text__icontains=query))
    if rid:
        qs = qs.filter(request_id=rid)
    page = Paginator(qs, 100).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/logs.html",
        {"page": page, "level": level, "logger": logger_name, "q": query, "request_id": rid, "levels": ["ERROR", "WARNING", "INFO"]},
    )


@superadmin_required
def audit_view(request):
    qs = AuditLog.objects.select_related("actor")
    action = request.GET.get("action", "").strip()
    actor = request.GET.get("actor", "").strip()
    community = request.GET.get("community", "")
    if action:
        qs = qs.filter(action__startswith=action)
    if actor:
        qs = qs.filter(actor__username__icontains=actor)
    if community:
        qs = qs.filter(community_id=community)
    page = Paginator(qs, 100).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/audit.html",
        {"page": page, "action": action, "actor": actor, "community": community, "communities": Community.objects.all()},
    )


@superadmin_required
def notifications_view(request):
    page = Paginator(Notification.objects.select_related("event", "community", "created_by"), 50).get_page(request.GET.get("page"))
    return render(request, "manage/notifications.html", {"page": page})


@superadmin_required
@require_POST
def retry_notification(request, pk):
    from django_q.tasks import async_task

    n = get_object_or_404(Notification, pk=pk)
    n.deliveries.filter(status=Delivery.Status.FAILED).update(status=Delivery.Status.PENDING)
    n.status = Notification.Status.QUEUED
    n.save(update_fields=["status"])
    async_task("apps.notify.services.deliver", n.pk)
    audit(request.user, "notification.retry", n)
    messages.success(request, "আবার পাঠানোর জন্য সারিতে রাখা হয়েছে।")
    return redirect("manage:notifications")


def _outbound_ip() -> str | None:
    try:
        with httpx.Client(timeout=10, headers={"User-Agent": settings.USER_AGENT}) as client:
            return client.get("https://api.ipify.org").text.strip()
    except httpx.HTTPError:
        return None


@superadmin_required
def health_view(request):
    site = SiteSettings.get()
    checks = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks.append(("ডেটাবেস", True, connection.vendor))
    except Exception as exc:  # noqa: BLE001
        checks.append(("ডেটাবেস", False, str(exc)[:200]))
    beat = Heartbeat.objects.filter(name="tick").first()
    fresh = bool(beat and (timezone.now() - beat.last_at).total_seconds() < 30 * 60)
    checks.append(("পটভূমির কাজ (worker)", fresh, timezone.localtime(beat.last_at).strftime("%Y-%m-%d %H:%M") if beat else "এখনো চলেনি"))
    checks.append(("উইকিমিডিয়া লগইন (OAuth)", bool(settings.OAUTH_LOGIN_CLIENT_ID), "login consumer" if settings.OAUTH_LOGIN_CLIENT_ID else "কনফিগার করা নেই"))
    email_beat = Heartbeat.objects.filter(name="login_email").first()
    if email_beat:
        granted = bool(email_beat.info.get("granted"))
        checks.append((
            "লগইনে উইকি ইমেইল পড়া",
            granted,
            "অনুমতি আছে" if granted else "লগইন কনজিউমারে ইমেইলের অনুমতি নেই: নতুন কনজিউমার লাগবে (docs/first-deploy.md দেখুন)",
        ))
    checks.append(("উইকিতে প্রকাশ (OAuth)", bool(settings.OAUTH_PUBLISH_CLIENT_ID), "publishing consumer" if settings.OAUTH_PUBLISH_CLIENT_ID else "কনফিগার করা নেই"))

    extra = {}
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "balance":
            provider = sms_provider(site)
            extra["balance"] = provider.balance() if provider else None
        elif action == "ip":
            extra["ip"] = _outbound_ip()
        elif action == "brevo":
            account = BrevoEmail(site).account()
            extra["brevo"] = account.get("plan") if account else None
        elif action == "test_email":
            result, provider = send_email(site, request.user.contact_email, "আড্ডাখানা: পরীক্ষামূলক ইমেইল", "এটি একটি পরীক্ষামূলক ইমেইল।")
            extra["test_email"] = f"{provider}: {'সফল' if result.ok else result.error}"
        elif action == "test_sms":
            provider = sms_provider(site)
            if provider and request.user.phone:
                result = provider.send_one(request.user.phone, "আড্ডাখানা: পরীক্ষামূলক SMS", True)
                extra["test_sms"] = "সফল" if result.ok else result.error
            else:
                extra["test_sms"] = "SMS চালু নেই বা আপনার প্রোফাইলে ফোন নম্বর নেই"
        audit(request.user, f"health.{action}")
    last_tick = (beat.info if beat else {}) or {}
    failed = Delivery.objects.filter(status=Delivery.Status.FAILED, created_at__gte=timezone.now() - timezone.timedelta(days=7)).count()
    return render(
        request,
        "manage/health.html",
        {"checks": checks, "extra": extra, "site": site, "last_tick": last_tick, "failed_deliveries": failed, "beats": Heartbeat.objects.all()},
    )


@superadmin_required
def users_view(request):
    query = request.GET.get("q", "").strip()
    qs = User.objects.order_by("username")
    if query:
        qs = qs.filter(Q(username__icontains=query) | Q(display_name__icontains=query))
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    banned = set(Ban.active().filter(community__isnull=True).values_list("user_id", flat=True))
    return render(request, "manage/users.html", {"page": page, "q": query, "banned": banned, "bans": Ban.active().select_related("user", "community", "created_by")[:50]})


@superadmin_required
@require_POST
def ban_user(request):
    user = User.objects.filter(username=normalize_username(request.POST.get("username", ""))).first()
    reason = request.POST.get("reason", "").strip()
    if not user or not reason:
        messages.error(request, "ব্যবহারকারী নাম ও কারণ দুটিই লাগবে।")
        return redirect("manage:users")
    Ban.objects.create(user=user, reason=reason, created_by=request.user)
    audit(request.user, "ban.create", user)
    messages.success(request, f"{user.username}: নিষিদ্ধ করা হয়েছে। তিনি আর লগইন করতে পারবেন না।")
    return redirect("manage:users")


@superadmin_required
@require_POST
def unban(request, pk):
    ban = get_object_or_404(Ban, pk=pk)
    ban.until = timezone.now()
    ban.save(update_fields=["until"])
    audit(request.user, "ban.lift", ban.user)
    messages.success(request, "নিষেধাজ্ঞা তুলে নেওয়া হয়েছে।")
    return redirect("manage:users")


@superadmin_required
@require_POST
def toggle_superadmin(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, "নিজের অনুমতি নিজে বদলানো যায় না।")
        return redirect("manage:users")
    user.is_superuser = user.is_staff = not user.is_superuser
    user.save(update_fields=["is_superuser", "is_staff"])
    audit(request.user, "superadmin.grant" if user.is_superuser else "superadmin.revoke", user)
    return redirect("manage:users")


@superadmin_required
def concerns_view(request):
    if request.method == "POST":
        report = get_object_or_404(ConcernReport, pk=request.POST.get("report"))
        report.handled = not report.handled
        report.save(update_fields=["handled"])
        audit(request.user, "concern.handled", report)
        return redirect("manage:concerns")
    reports = ConcernReport.objects.select_related("event", "reporter")[:100]
    return render(request, "manage/concerns.html", {"reports": reports})
