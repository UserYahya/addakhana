from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.accounts.wikimedia import FLAG_LABELS, global_user_info
from apps.core.audit import audit
from apps.core.models import SiteSettings
from apps.notify.services import notify, tool_url

from . import services
from .forms import AddMembersForm, CommunityForm, ImportFromPageForm, JoinRequestForm, RoleForm
from .models import Community, CommunityRole, JoinRequest, Membership
from .permissions import clear_cache, is_chief, is_coordinator, is_member, member_community_ids, superadmin_required


def _community_or_404(slug) -> Community:
    return get_object_or_404(Community, slug=slug)


def _require_coordinator(user, community):
    if not is_coordinator(user, community):
        raise PermissionDenied


@login_required
def community_list(request):
    communities = Community.objects.exclude(status=Community.Status.INACTIVE).annotate(
        members=Count("memberships", filter=Q(memberships__status=Membership.Status.ACTIVE))
    )
    mine = member_community_ids(request.user)
    pending = set(
        JoinRequest.objects.filter(user=request.user, status=JoinRequest.Status.PENDING).values_list("community_id", flat=True)
    )
    return render(request, "communities/list.html", {"communities": communities, "mine": mine, "pending": pending})


@superadmin_required
def community_create(request):
    form = CommunityForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        community = form.save()
        audit(request.user, "community.create", community, community)
        messages.success(request, "সম্প্রদায় তৈরি হলো। এবার প্রধান সমন্বয়ক ঠিক করুন।")
        return redirect("communities:roles", community.slug)
    return render(request, "communities/form.html", {"form": form})


@superadmin_required
def community_edit(request, slug):
    community = _community_or_404(slug)
    form = CommunityForm(request.POST or None, instance=community)
    if request.method == "POST" and form.is_valid():
        form.save()
        audit(request.user, "community.edit", community, community)
        messages.success(request, "সেভ হয়েছে।")
        return redirect("communities:detail", community.slug)
    return render(request, "communities/form.html", {"form": form, "community": community})


@login_required
def community_detail(request, slug):
    community = _community_or_404(slug)
    user = request.user
    coordinator = is_coordinator(user, community)
    if not (coordinator or is_member(user, community)):
        # Visitors see only the public summary and can ask to join.
        return render(
            request,
            "communities/visitor.html",
            {
                "community": community,
                "form": JoinRequestForm(),
                "pending": JoinRequest.objects.filter(community=community, user=user, status=JoinRequest.Status.PENDING).exists(),
                "coordinators": community.coordinators(),
            },
        )
    from apps.events.models import Event

    context = {
        "community": community,
        "coordinator": coordinator,
        "chief": is_chief(user, community),
        "roles": community.roles.select_related("user").order_by("role"),
        "upcoming": Event.objects.filter(community=community, status=Event.Status.PUBLISHED, end_at__gt=timezone.now()).order_by("start_at"),
    }
    if coordinator:
        query = request.GET.get("q", "").strip()
        members = (
            Membership.objects.filter(community=community, status=Membership.Status.ACTIVE)
            .select_related("user", "added_by")
            .order_by("user__username")
        )
        if query:
            members = members.filter(Q(user__username__icontains=query) | Q(user__display_name__icontains=query))
        context.update(
            {
                "members": members,
                "query": query,
                "member_count": Membership.objects.filter(community=community, status=Membership.Status.ACTIVE).count(),
                "requests": community.join_requests.filter(status=JoinRequest.Status.PENDING).select_related("user"),
                "flag_labels": FLAG_LABELS,
            }
        )
    return render(request, "communities/detail.html", context)


def _review_checks(request, community, checks, source):
    request.session[f"member_checks_{community.pk}"] = [
        {"username": c.username, "central_id": c.central_id} for c in checks if c.ok and not c.already_member
    ]
    return render(
        request,
        "communities/members_review.html",
        {"community": community, "checks": checks, "source": source, "flag_labels": FLAG_LABELS},
    )


@login_required
def members_add(request, slug):
    community = _community_or_404(slug)
    _require_coordinator(request.user, community)
    if request.method == "POST" and request.POST.get("step") == "confirm":
        return _confirm_members(request, community)
    form = AddMembersForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        checks = services.check_usernames(community, form.cleaned_data["usernames"])
        return _review_checks(request, community, checks, "manual")
    return render(request, "communities/members_add.html", {"community": community, "form": form, "import_form": ImportFromPageForm()})


@login_required
def members_import(request, slug):
    community = _community_or_404(slug)
    _require_coordinator(request.user, community)
    form = ImportFromPageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        from apps.wikisync.api import WikiClient, WikiError
        from apps.wikisync.builder import find_participant_usernames

        try:
            with WikiClient() as wiki:
                page = wiki.page(form.cleaned_data["title"])
        except WikiError:
            page = None
        if page is None or not page.exists:
            form.add_error("title", "এই নামে কোনো পাতা পাওয়া গেল না।")
        else:
            names = find_participant_usernames(page.content)
            if not names:
                form.add_error("title", "পাতায় {{অংশগ্রহণকারী}} তালিকা পাওয়া গেল না।")
            else:
                checks = services.check_usernames(community, "\n".join(names))
                return _review_checks(request, community, checks, page.title)
    return render(request, "communities/members_add.html", {"community": community, "form": AddMembersForm(), "import_form": form})


def _confirm_members(request, community):
    stored = {c["username"]: c for c in request.session.get(f"member_checks_{community.pk}", [])}
    chosen = request.POST.getlist("username")
    added = []
    for name in chosen:
        entry = stored.get(name)
        if not entry:
            continue
        check = global_user_info(central_id=entry["central_id"])
        if not check.ok:
            continue
        user = services.user_for_check(check)
        services.add_member(community, user, request.user)
        added.append(user)
        notify(
            "member_added",
            "user",
            user=user,
            community=community,
            email=bool(user.contact_email),
            context={"community": community.name, "link": tool_url("/")},
        )
    request.session.pop(f"member_checks_{community.pk}", None)
    messages.success(request, f"{len(added)} জন সদস্য যোগ হয়েছেন।")
    return redirect("communities:detail", community.slug)


@login_required
def member_remove(request, slug, user_id):
    community = _community_or_404(slug)
    _require_coordinator(request.user, community)
    member = get_object_or_404(User, pk=user_id)
    if request.method == "POST":
        cancelled = services.remove_member(community, member, request.user, cancel_future=True)
        messages.success(request, f"{member.name}-কে বাদ দেওয়া হয়েছে। সামনের {cancelled}টি নিবন্ধনও বাতিল হলো।")
        return redirect("communities:detail", community.slug)
    return render(request, "communities/member_remove.html", {"community": community, "member": member})


@login_required
def roles(request, slug):
    community = _community_or_404(slug)
    user = request.user
    if not (user.is_superadmin or is_chief(user, community)):
        raise PermissionDenied
    form = RoleForm(request.POST or None)
    if not user.is_superadmin:
        form.fields["role"].choices = [("deputy", "সহ-সমন্বয়ক")]
    site = SiteSettings.get()
    if request.method == "POST" and form.is_valid():
        check = global_user_info(username=form.cleaned_data["username"])
        role = form.cleaned_data["role"]
        deputies = community.roles.filter(role=CommunityRole.Role.DEPUTY).count()
        if not check.ok:
            form.add_error("username", "অ্যাকাউন্টটা পাওয়া যায়নি, বা সেটা অবরুদ্ধ।")
        elif role == "deputy" and deputies >= site.max_deputies:
            form.add_error("role", f"সর্বোচ্চ {site.max_deputies} জন সহ-সমন্বয়ক থাকতে পারেন।")
        else:
            member = services.user_for_check(check)
            if role == "chief":
                community.roles.filter(role=CommunityRole.Role.CHIEF).update(role=CommunityRole.Role.DEPUTY)
            CommunityRole.objects.update_or_create(community=community, user=member, defaults={"role": role, "assigned_by": user})
            services.add_member(community, member, user)
            clear_cache(member)
            audit(user, "role.assign", member, community, role=role)
            messages.success(request, f"{member.name}: দায়িত্ব দেওয়া হয়েছে।")
            return redirect("communities:roles", community.slug)
    return render(
        request,
        "communities/roles.html",
        {"community": community, "form": form, "roles": community.roles.select_related("user").order_by("role"), "max_deputies": site.max_deputies},
    )


@login_required
@require_POST
def role_remove(request, slug, role_id):
    community = _community_or_404(slug)
    role = get_object_or_404(CommunityRole, pk=role_id, community=community)
    if not (request.user.is_superadmin or (is_chief(request.user, community) and role.role == CommunityRole.Role.DEPUTY)):
        raise PermissionDenied
    audit(request.user, "role.remove", role.user, community, role=role.role)
    clear_cache(role.user)
    role.delete()
    messages.success(request, "দায়িত্ব সরানো হলো; তিনি সাধারণ সদস্য হিসেবে থাকছেন।")
    return redirect("communities:roles", community.slug)


@login_required
@require_POST
def join_request(request, slug):
    community = _community_or_404(slug)
    if is_member(request.user, community):
        return redirect("communities:detail", community.slug)
    form = JoinRequestForm(request.POST)
    if form.is_valid():
        obj, created = JoinRequest.objects.get_or_create(
            community=community, user=request.user, status=JoinRequest.Status.PENDING, defaults={"message": form.cleaned_data["message"]}
        )
        if created:
            audit(request.user, "join.request", obj, community)
            notify(
                "custom",
                "coordinators",
                community=community,
                context={
                    "title": f"{community.name}: যোগ দেওয়ার অনুরোধ",
                    "message": f"{request.user.name} ({request.user.username}) সম্প্রদায়ে যোগ দিতে চান।",
                    "link": tool_url(reverse("communities:detail", args=[community.slug])),
                },
            )
        messages.success(request, "অনুরোধ পাঠানো হয়েছে। সমন্বয়কেরা দেখে জানাবেন।")
    return redirect("communities:detail", community.slug)


@login_required
@require_POST
def join_decide(request, slug, pk, decision):
    community = _community_or_404(slug)
    _require_coordinator(request.user, community)
    jr = get_object_or_404(JoinRequest, pk=pk, community=community, status=JoinRequest.Status.PENDING)
    jr.decided_by = request.user
    jr.decided_at = timezone.now()
    if decision == "approve":
        check = global_user_info(central_id=jr.user.central_id) if jr.user.central_id else global_user_info(username=jr.user.username)
        if check.locked:
            messages.error(request, "অ্যাকাউন্টটা বৈশ্বিকভাবে অবরুদ্ধ; যোগ করা যাবে না।")
            return redirect("communities:detail", community.slug)
        jr.status = JoinRequest.Status.APPROVED
        services.add_member(community, jr.user, request.user)
        text = f"{community.name}-এ যোগ দেওয়ার অনুরোধ অনুমোদিত হয়েছে। এখন থেকে আয়োজনের আমন্ত্রণ পাবেন।"
    else:
        jr.status = JoinRequest.Status.DECLINED
        text = f"{community.name}-এ যোগ দেওয়ার অনুরোধ এবার অনুমোদন পায়নি।"
    jr.save()
    audit(request.user, f"join.{jr.status}", jr, community)
    notify("join_decided", "user", user=jr.user, community=community, message=text, context={"community": community.name, "link": tool_url("/")})
    return redirect("communities:detail", community.slug)
