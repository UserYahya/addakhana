import json
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.communities.permissions import is_globally_banned
from apps.core.audit import audit
from apps.core.logging import get_logger
from apps.core.models import SiteSettings
from apps.notify.services import notify, send_otp, tool_url, verify_otp

from . import wikimedia
from .forms import AvatarForm, DeleteAccountForm, DevLoginForm, OtpForm, ProfileForm
from .models import User, normalize_username

log = get_logger("accounts")
EMAIL_SALT = "addakhana.email"


def _safe_next(request, value, default="/"):
    if value and url_has_allowed_host_and_scheme(value, {request.get_host()}, request.is_secure()):
        return value
    return default


def login_page(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request, request.GET.get("next")))
    return render(request, "core/landing.html", {"next": request.GET.get("next", ""), "dev_login": settings.DEV_LOGIN})


def oauth_start(request):
    if not settings.OAUTH_LOGIN_CLIENT_ID:
        messages.error(request, "উইকিমিডিয়া লগইন এখনো চালু হয়নি (OAuth কনজিউমার সেট করা নেই)।")
        return redirect("accounts:login")
    verifier, challenge = wikimedia.pkce_pair()
    state = secrets.token_urlsafe(24)
    request.session["oauth_login"] = {"state": state, "verifier": verifier, "next": _safe_next(request, request.GET.get("next"))}
    return redirect(
        wikimedia.authorize_url(settings.OAUTH_LOGIN_CLIENT_ID, tool_url(reverse("accounts:oauth_callback")), state, challenge)
    )


def oauth_callback(request):
    pending = request.session.pop("oauth_login", None)
    if not pending or request.GET.get("state") != pending["state"] or "code" not in request.GET:
        messages.error(request, "লগইন হয়নি। আবার চেষ্টা করুন।")
        return redirect("accounts:login")
    try:
        token = wikimedia.exchange_code(
            settings.OAUTH_LOGIN_CLIENT_ID,
            settings.OAUTH_LOGIN_CLIENT_SECRET,
            request.GET["code"],
            tool_url(reverse("accounts:oauth_callback")),
            pending["verifier"],
        )
        profile = wikimedia.fetch_profile(token["access_token"])
    except wikimedia.OAuthError:
        messages.error(request, "উইকিমিডিয়া থেকে উত্তর পাওয়া যায়নি। কিছুক্ষণ পর আবার চেষ্টা করুন।")
        return redirect("accounts:login")
    return _finish_login(request, profile, pending.get("next") or "/")


def _refuse(request, reason: str):
    log.info("Login refused: %s", reason)
    return render(request, "accounts/refused.html", {"reason": reason}, status=403)


def _finish_login(request, profile: dict, next_url: str):
    central_id = int(profile.get("sub") or 0) or None
    username = normalize_username(profile.get("username", ""))
    if not central_id or not username:
        return _refuse(request, "profile")
    if profile.get("blocked"):
        return _refuse(request, "blocked")
    check = wikimedia.global_user_info(central_id=central_id)
    if check.locked:
        return _refuse(request, "locked")
    user = User.objects.filter(central_id=central_id).first() or User.objects.filter(username=username, central_id__isnull=True).first()
    if user is None:
        user = User(username=username, central_id=central_id)
        user.set_unusable_password()
    if not user.is_active:
        return _refuse(request, "inactive")
    if user.username != username and not User.objects.filter(username=username).exclude(pk=user.pk).exists():
        user.username = username
    user.central_id = central_id
    if profile.get("email") and profile.get("confirmed_email", True):
        user.wiki_email = profile["email"]
    if check.exists:
        wikimedia.apply_check_to_user(user, check)
    user.save()
    if is_globally_banned(user):
        return _refuse(request, "banned")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    audit(user, "login")
    return redirect(next_url)


def dev_login(request):
    """Local development only: log in as any username without OAuth."""
    if not settings.DEV_LOGIN:
        raise Http404
    form = DevLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        username = normalize_username(form.cleaned_data["username"])
        user = User.objects.filter(username=username).first()
        if user is None:
            user = User(username=username, wiki_email=f"{username.replace(' ', '.').lower()}@example.org")
            user.set_unusable_password()
            user.save()
        if form.cleaned_data["superadmin"] and not user.is_superuser:
            user.is_superuser = user.is_staff = True
            user.save(update_fields=["is_superuser", "is_staff"])
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect(_safe_next(request, request.GET.get("next")))
    return render(request, "accounts/dev_login.html", {"form": form, "users": User.objects.order_by("username")[:50]})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("accounts:login")


def _send_email_verification(request, user):
    token = signing.dumps({"u": user.pk, "e": user.email_override}, salt=EMAIL_SALT)
    # The verification goes to the new address, which is not yet the contact address,
    # so it is sent directly rather than through a Notification.
    from apps.notify.messages import render as render_msg
    from apps.notify.messages import template_for
    from apps.notify.providers import send_email

    subject, body = template_for("email_verify", "email")
    ctx = {"name": user.name, "tool": SiteSettings.get().tool_name, "link": tool_url(reverse("accounts:verify_email", args=[token]))}
    send_email(SiteSettings.get(), user.email_override, render_msg(subject, ctx), render_msg(body, ctx), transactional=True)


def _profile_form_view(request, onboarding: bool):
    site = SiteSettings.get()
    user = request.user
    old_email, old_phone = user.email_override, user.phone
    form = ProfileForm(request.POST or None, instance=user, site=site, onboarding=onboarding)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        if "email_override" in form.cleaned_data:
            user.email_override = form.cleaned_data["email_override"]
            if user.email_override != old_email:
                user.email_override_verified = False
        if "phone" in form.cleaned_data:
            user.phone = form.cleaned_data["phone"]
            if user.phone != old_phone:
                user.phone_verified_at = None
        if onboarding:
            user.agreements_version = site.agreements_version
            user.agreements_accepted_at = timezone.now()
        user.save()
        audit(user, "profile.onboard" if onboarding else "profile.update")
        if user.email_override and not user.email_override_verified:
            _send_email_verification(request, user)
            messages.info(request, "নতুন ইমেইল ঠিকানায় একটা লিংক পাঠিয়েছি; সেটায় চাপলেই নিশ্চিত হবে।")
        if user.phone and not user.phone_verified_at and site.feature_phone_otp:
            return redirect("accounts:verify_phone")
        messages.success(request, "সেভ হয়েছে।")
        return redirect(_safe_next(request, request.GET.get("next")) if onboarding else "accounts:profile")
    template = "accounts/onboarding.html" if onboarding else "accounts/profile.html"
    context = {"form": form, "site": site}
    if not onboarding:
        context["avatar_form"] = AvatarForm(user=user)
    return render(request, template, context)


@login_required
@require_POST
def avatar(request):
    """Save, re-crop or remove the profile photo (a Wikimedia Commons file)."""
    user = request.user
    if request.POST.get("remove"):
        user.clear_avatar()
        user.save()
        audit(user, "profile.avatar", removed=True)
        messages.success(request, "ছবি সরানো হয়েছে।")
        return redirect("accounts:profile")
    form = AvatarForm(request.POST, user=user)
    if not form.is_valid():
        site = SiteSettings.get()
        return render(request, "accounts/profile.html", {"form": ProfileForm(instance=user, site=site), "site": site, "avatar_form": form}, status=400)
    if not form.cleaned_data["source"]:
        user.clear_avatar()
    else:
        photo = form.photo
        user.avatar_file, user.avatar_url, user.avatar_ratio = photo["title"], photo["thumb"], photo["ratio"]
        user.avatar_x, user.avatar_y, user.avatar_zoom = form.cleaned_data["x"], form.cleaned_data["y"], form.cleaned_data["zoom"]
    user.save()
    audit(user, "profile.avatar", file=user.avatar_file)
    messages.success(request, "ছবি সেভ হয়েছে।")
    return redirect("accounts:profile")


@login_required
def avatar_preview(request):
    """Look up a Commons file for the live preview on the profile page."""
    from .commons import CommonsError, file_title, lookup, page_url

    title = file_title(request.GET.get("source", ""))
    if not title:
        return JsonResponse({"ok": False, "error": CommonsError("link").message})
    try:
        photo = lookup(title)
    except CommonsError as exc:
        return JsonResponse({"ok": False, "error": exc.message})
    return JsonResponse({"ok": True, "title": photo["title"], "thumb": photo["thumb"], "ratio": photo["ratio"], "page": page_url(photo["title"])})


@login_required
def onboarding(request):
    return _profile_form_view(request, onboarding=True)


@login_required
def profile(request):
    return _profile_form_view(request, onboarding=False)


def verify_email(request, token):
    try:
        data = signing.loads(token, salt=EMAIL_SALT, max_age=7 * 24 * 3600)
    except signing.BadSignature:
        messages.error(request, "লিংকটা কাজ করছে না, বা মেয়াদ শেষ।")
        return redirect("core:home")
    user = User.objects.filter(pk=data.get("u")).first()
    if user and user.email_override == data.get("e"):
        user.email_override_verified = True
        user.email_bounced = False
        user.save(update_fields=["email_override_verified", "email_bounced"])
        messages.success(request, "ইমেইল ঠিকানা নিশ্চিত হলো।")
    return redirect("core:home")


@login_required
def verify_phone(request):
    site = SiteSettings.get()
    if not (site.feature_phone and site.feature_phone_otp and request.user.phone):
        return redirect("accounts:profile")
    form = OtpForm(request.POST or None)
    if request.method == "POST" and request.POST.get("resend"):
        sent = send_otp(request.user)
        messages.info(request, "নতুন কোড পাঠানো হয়েছে।" if sent else "এখন কোড পাঠানো যাচ্ছে না; একটু পরে চেষ্টা করুন।")
        return redirect("accounts:verify_phone")
    if request.method == "POST" and form.is_valid():
        if verify_otp(request.user, form.cleaned_data["code"]):
            messages.success(request, "মোবাইল নম্বর নিশ্চিত হলো।")
            return redirect("core:home")
        form.add_error("code", "কোডটা মিলল না, বা মেয়াদ শেষ।")
    elif request.method == "GET" and not request.GET.get("sent"):
        send_otp(request.user)
        return redirect(f"{reverse('accounts:verify_phone')}?sent=1")
    return render(request, "accounts/verify_phone.html", {"form": form})


@login_required
def export_data(request):
    user = request.user
    data = {
        "username": user.username,
        "display_name": user.display_name,
        "wiki_email": user.wiki_email,
        "email_override": user.email_override,
        "phone": user.phone,
        "photo_consent": user.photo_consent,
        "profile_photo": {"commons_file": user.avatar_file, "x": user.avatar_x, "y": user.avatar_y, "zoom": user.avatar_zoom} if user.avatar_file else None,
        "notifications": {
            "new_email": user.notify_new_email,
            "new_sms": user.notify_new_sms,
            "updates_email": user.notify_updates_email,
            "updates_sms": user.notify_updates_sms,
        },
        "memberships": [
            {"community": m.community.name, "status": m.status, "added_at": m.added_at.isoformat()}
            for m in user.memberships.select_related("community")
        ],
        "registrations": [
            {
                "event": r.event.title,
                "date": r.event.start_at.isoformat(),
                "status": r.status,
                "attended": r.attended,
                "answers": {a.question.label: a.value for a in r.answers.select_related("question")},
            }
            for r in user.registrations.select_related("event")
        ],
    }
    audit(user, "profile.export")
    response = HttpResponse(json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="addakhana-my-data.json"'
    return response


@login_required
def delete_account(request):
    form = DeleteAccountForm(request.POST or None)
    user = request.user
    if request.method == "POST" and form.is_valid():
        if normalize_username(form.cleaned_data["confirm"]) != user.username:
            form.add_error("confirm", "ব্যবহারকারী নাম মিলল না।")
        else:
            from apps.events.models import Answer

            Answer.objects.filter(registration__user=user).delete()
            user.memberships.all().delete()
            user.community_roles.all().delete()
            audit(user, "profile.delete")
            user.username = f"অপসারিত-{user.pk}"
            user.central_id = None
            user.display_name = ""
            user.wiki_email = ""
            user.email_override = ""
            user.phone = ""
            user.photo_consent = ""
            user.clear_avatar()
            user.is_active = False
            user.save()
            logout(request)
            messages.success(request, "আপনার অ্যাকাউন্ট আর যোগাযোগের তথ্য মুছে দেওয়া হয়েছে।")
            return redirect("accounts:login")
    return render(request, "accounts/delete.html", {"form": form})
