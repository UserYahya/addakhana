from datetime import datetime

from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from apps.accounts.models import User, normalize_username
from apps.communities.models import Community, CommunityRole

from .maps import clean_map_url
from .models import PRESET_CHOICES, Event, EventQuestion, Venue


def _aware(day, clock) -> datetime:
    return timezone.make_aware(datetime.combine(day, clock), timezone.get_current_timezone())


class EventForm(forms.ModelForm):
    """The coordinator's event form. Sections mirror the on-wiki infobox."""

    community = forms.ModelChoiceField(queryset=Community.objects.none(), label="আয়োজক সম্প্রদায়")
    date = forms.DateField(label="তারিখ", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    start_time = forms.TimeField(label="শুরু", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))
    end_time = forms.TimeField(label="শেষ", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))
    saved_venue = forms.ModelChoiceField(
        queryset=Venue.objects.none(), required=False, label="সংরক্ষিত ভেন্যু", empty_label="— নতুন জায়গা লিখুন —"
    )
    save_venue = forms.BooleanField(required=False, label="জায়গাটা পরের আয়োজনের জন্য সেভ করে রাখুন")
    registration_closes = forms.DateTimeField(
        required=False, label="নিবন্ধন বন্ধ হবে", widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
    )
    extra_invitees_text = forms.CharField(
        required=False,
        label="অন্য সম্প্রদায়ের অতিথি",
        help_text="প্রতি লাইনে একটা ব্যবহারকারী নাম। শুধু যাঁরা আগেই আড্ডাখানায় আছেন।",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    presets = forms.MultipleChoiceField(
        required=False, choices=PRESET_CHOICES, label="তৈরি প্রশ্ন থেকে বেছে নিন", widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = Event
        fields = [
            "community", "kind", "mode", "title", "subtitle", "co_organisers", "partner", "intro", "agenda",
            "venue_name", "area", "address", "map_url", "district", "division", "online_details",
            "contacts", "capacity", "waitlist", "approval_required", "venue_registrants_only", "show_attendees",
            "facebook_event_id", "hashtag", "commons_category",
        ]
        widgets = {
            "intro": forms.Textarea(attrs={"rows": 3}),
            "agenda": forms.Textarea(attrs={"rows": 4}),
            "address": forms.Textarea(attrs={"rows": 2, "placeholder": "বাড়ি, রোড, এলাকা; কোন গেট দিয়ে ঢুকবেন"}),
            "map_url": forms.TextInput(attrs={"inputmode": "url", "autocomplete": "off", "placeholder": "https://maps.app.goo.gl/…"}),
            "online_details": forms.Textarea(attrs={"rows": 2, "placeholder": "মিটিং লিংক, আইডি, পাসকোড"}),
            "co_organisers": forms.CheckboxSelectMultiple,
            "contacts": forms.CheckboxSelectMultiple,
            "mode": forms.RadioSelect,
        }
        help_texts = {
            "map_url": "গুগল ম্যাপে জায়গাটা খুঁজে “শেয়ার” চেপে লিংকটা কপি করে দিন। ঠিকানার মতোই এটাও শুধু নিবন্ধিতরা দেখবেন, উইকিতে যাবে না।",
        }

    def __init__(self, *args, communities=None, user=None, proposal=False, questions_enabled=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.proposal = proposal
        communities = communities if communities is not None else Community.objects.none()
        self.fields["community"].queryset = communities
        instance = self.instance
        community = instance.community if instance.pk else (communities.first() if communities is not None else None)
        if self.data.get("community"):
            community = communities.filter(pk=self.data.get("community")).first() or community
        if instance.pk:
            self.fields["community"].disabled = True
            start = timezone.localtime(instance.start_at)
            self.initial.update(
                {
                    "date": start.date(),
                    "start_time": start.time(),
                    "end_time": timezone.localtime(instance.end_at).time(),
                    "registration_closes": timezone.localtime(instance.registration_closes_at) if instance.registration_closes_at else None,
                    "extra_invitees_text": "\n".join(instance.extra_invitees.values_list("username", flat=True)),
                }
            )
        if community is not None:
            self.fields["co_organisers"].queryset = Community.objects.exclude(pk=community.pk).exclude(status=Community.Status.INACTIVE)
            self.fields["saved_venue"].queryset = community.venues.all()
            contact_ids = set(CommunityRole.objects.filter(community=community).values_list("user_id", flat=True))
            if instance.proposed_by_id:
                contact_ids.add(instance.proposed_by_id)
            if proposal and user:
                contact_ids.add(user.pk)
            self.fields["contacts"].queryset = User.objects.filter(pk__in=contact_ids).order_by("username")
            if not instance.pk:
                self.initial.setdefault("district", community.district)
                self.initial.setdefault("division", community.division)
        self.fields["contacts"].label_from_instance = lambda u: f"{u.name} ({u.username})"
        self.fields["co_organisers"].label_from_instance = lambda c: c.name
        for name in ("co_organisers", "contacts", "partner", "subtitle", "facebook_event_id", "commons_category", "capacity"):
            self.fields[name].required = False
        if proposal:
            for name in ("approval_required", "extra_invitees_text"):
                self.fields.pop(name, None)
        if not questions_enabled:
            self.fields.pop("presets", None)

    def clean_map_url(self):
        return clean_map_url(self.cleaned_data.get("map_url"))

    def clean(self):
        data = super().clean()
        day, start, end = data.get("date"), data.get("start_time"), data.get("end_time")
        if day and start and end:
            data["start_at"] = _aware(day, start)
            data["end_at"] = _aware(day, end)
            if data["end_at"] <= data["start_at"]:
                self.add_error("end_time", "শেষের সময়টা শুরুর পরে হতে হবে।")
        venue = data.get("saved_venue")
        if venue:
            for field in ("venue_name", "area", "address", "map_url", "district", "division"):
                source = "name" if field == "venue_name" else field
                if not data.get(field):
                    data[field] = getattr(venue, source)
        invitees = []
        missing = []
        for line in (data.get("extra_invitees_text") or "").splitlines():
            name = normalize_username(line)
            if not name:
                continue
            found = User.objects.filter(username=name, is_active=True).first()
            (invitees if found else missing).append(found or name)
        if missing:
            self.add_error("extra_invitees_text", "এঁরা এখনো আড্ডাখানায় নেই: " + ", ".join(missing))
        data["extra_invitees"] = invitees
        return data

    def save(self, commit=True):
        event = super().save(commit=False)
        data = self.cleaned_data
        event.start_at = data["start_at"]
        event.end_at = data["end_at"]
        event.registration_closes_at = data.get("registration_closes")
        if data.get("saved_venue"):
            event.venue = data["saved_venue"]
        if commit:
            event.save()
            self.save_m2m()
            if "extra_invitees_text" in self.fields:
                event.extra_invitees.set(data.get("extra_invitees", []))
            if data.get("save_venue") and event.venue_name and not data.get("saved_venue"):
                event.venue = Venue.objects.create(
                    community=event.community,
                    name=event.venue_name,
                    area=event.area,
                    address=event.address,
                    map_url=event.map_url,
                    district=event.district,
                    division=event.division,
                )
                event.save(update_fields=["venue"])
            from .models import QUESTION_PRESETS

            next_order = event.questions.count()
            for key in data.get("presets") or []:
                preset = QUESTION_PRESETS[key]
                if not event.questions.filter(label=preset["label"]).exists():
                    EventQuestion.objects.create(event=event, order=next_order, **preset)
                    next_order += 1
        return event


class HostEventForm(forms.ModelForm):
    """What an approved proposer (host) may change without a coordinator."""

    class Meta:
        model = Event
        fields = ["subtitle", "intro", "agenda", "commons_category", "hashtag"]
        widgets = {"intro": forms.Textarea(attrs={"rows": 3}), "agenda": forms.Textarea(attrs={"rows": 4})}


class QuestionForm(forms.ModelForm):
    options_text = forms.CharField(
        required=False, label="বিকল্পগুলো", help_text="প্রতি লাইনে একটা (শুধু বেছে নেওয়ার প্রশ্নে)", widget=forms.Textarea(attrs={"rows": 2})
    )

    class Meta:
        model = EventQuestion
        fields = ["label", "kind", "help_text", "required", "sensitive", "order"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["options_text"] = "\n".join(self.instance.options or [])
        self.fields["order"].required = False
        self.fields["label"].required = False

    def clean(self):
        data = super().clean()
        options = [line.strip() for line in (data.get("options_text") or "").splitlines() if line.strip()]
        if data.get("kind") in (EventQuestion.Kind.SINGLE, EventQuestion.Kind.MULTI) and data.get("label") and len(options) < 2:
            self.add_error("options_text", "অন্তত দুটো বিকল্প দিন।")
        data["options"] = options
        return data

    def save(self, commit=True):
        question = super().save(commit=False)
        question.options = self.cleaned_data.get("options", [])
        if question.order is None:
            question.order = 0
        if commit:
            question.save()
        return question

    def has_changed(self):
        # Blank extra forms are ignored.
        return bool(self.data.get(self.add_prefix("label"))) and super().has_changed()


QuestionFormSet = inlineformset_factory(Event, EventQuestion, form=QuestionForm, extra=1, can_delete=True)


class RegistrationForm(forms.Form):
    publish_name = forms.BooleanField(
        required=False, initial=True, label="আয়োজন শেষে উইকি পাতার অংশগ্রহণকারীদের তালিকায় আমার নাম দেওয়া যাবে"
    )

    def __init__(self, *args, questions=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.questions = list(questions)
        for q in self.questions:
            name = f"q_{q.pk}"
            common = {"label": q.label, "required": q.required, "help_text": q.help_text}
            if q.kind == EventQuestion.Kind.PARAGRAPH:
                field = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000, **common)
            elif q.kind == EventQuestion.Kind.SINGLE:
                field = forms.ChoiceField(choices=[(o, o) for o in q.options], widget=forms.RadioSelect, **common)
            elif q.kind == EventQuestion.Kind.MULTI:
                field = forms.MultipleChoiceField(choices=[(o, o) for o in q.options], widget=forms.CheckboxSelectMultiple, **common)
            elif q.kind == EventQuestion.Kind.YESNO:
                field = forms.ChoiceField(choices=[("হ্যাঁ", "হ্যাঁ"), ("না", "না")], widget=forms.RadioSelect, **common)
            elif q.kind == EventQuestion.Kind.NUMBER:
                field = forms.IntegerField(min_value=0, **common)
            else:
                field = forms.CharField(max_length=300, **common)
            field.sensitive = q.sensitive
            self.fields[name] = field
        # Keep the wiki-name choice last.
        self.fields["publish_name"] = self.fields.pop("publish_name")

    def answers(self) -> dict:
        out = {}
        for q in self.questions:
            value = self.cleaned_data.get(f"q_{q.pk}")
            if value in (None, "", []):
                continue
            out[q.pk] = ", ".join(value) if isinstance(value, list) else str(value)
        return out


class PublishForm(forms.Form):
    notify_email = forms.BooleanField(required=False, initial=True, label="ইমেইলে আমন্ত্রণ পাঠান")
    notify_sms = forms.BooleanField(required=False, initial=False, label="SMS-এ আমন্ত্রণ পাঠান")


class NotifyChangeForm(forms.Form):
    message = forms.CharField(label="বার্তা", widget=forms.Textarea(attrs={"rows": 3}), max_length=600)
    email = forms.BooleanField(required=False, initial=True, label="ইমেইল")
    sms = forms.BooleanField(required=False, initial=True, label="SMS")
    reconfirm = forms.BooleanField(required=False, label="নতুন সময়ে আসতে পারবেন কি না, আবার জিজ্ঞেস করুন")


class CancelForm(forms.Form):
    message = forms.CharField(
        label="বার্তা", widget=forms.Textarea(attrs={"rows": 3}), max_length=600, initial="দুঃখিত, আয়োজনটা বাতিল করতে হচ্ছে।"
    )
    email = forms.BooleanField(required=False, initial=True, label="ইমেইল")
    sms = forms.BooleanField(required=False, initial=True, label="SMS")


class CustomMessageForm(forms.Form):
    audience = forms.ChoiceField(
        label="কাদের", choices=[("confirmed", "শুধু নিবন্ধিত"), ("registrants", "নিবন্ধিত ও অপেক্ষার তালিকায় থাকা"), ("members", "সম্প্রদায়ের সব সদস্য")]
    )
    message = forms.CharField(label="বার্তা", widget=forms.Textarea(attrs={"rows": 3}), max_length=600)
    email = forms.BooleanField(required=False, initial=True, label="ইমেইল")
    sms = forms.BooleanField(required=False, label="SMS")


class ReviewForm(forms.Form):
    comment = forms.CharField(required=False, label="প্রস্তাবককে কিছু বলবেন? (ঐচ্ছিক)", widget=forms.Textarea(attrs={"rows": 3}), max_length=1000)
    notify_email = forms.BooleanField(required=False, initial=True, label="অনুমোদনের পর ইমেইলে আমন্ত্রণ পাঠান")
    notify_sms = forms.BooleanField(required=False, label="অনুমোদনের পর SMS-এ আমন্ত্রণ পাঠান")


class NotesForm(forms.Form):
    body = forms.CharField(
        required=False,
        label="সভার নোট",
        help_text="প্রতি লাইনে একটা পয়েন্ট লিখুন; উইকিতে এগুলো তালিকা হয়ে যাবে।",
        widget=forms.Textarea(attrs={"rows": 8}),
        max_length=10000,
    )


class ChangeRequestForm(forms.Form):
    date = forms.DateField(required=False, label="নতুন তারিখ", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    start_time = forms.TimeField(required=False, label="নতুন শুরুর সময়", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))
    end_time = forms.TimeField(required=False, label="নতুন শেষের সময়", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))
    venue_name = forms.CharField(required=False, label="নতুন ভেন্যু", max_length=200)
    area = forms.CharField(required=False, label="এলাকা", max_length=120)
    address = forms.CharField(required=False, label="পূর্ণ ঠিকানা", widget=forms.Textarea(attrs={"rows": 2}))
    map_url = forms.CharField(
        required=False,
        label="নতুন গুগল ম্যাপের লিংক",
        max_length=500,
        widget=forms.TextInput(attrs={"inputmode": "url", "autocomplete": "off", "placeholder": "https://maps.app.goo.gl/…"}),
    )
    capacity = forms.IntegerField(required=False, min_value=1, label="নতুন আসন সংখ্যা")
    cancel = forms.BooleanField(required=False, label="আয়োজনটা বাতিল করতে চাই")
    comment = forms.CharField(label="কারণ", widget=forms.Textarea(attrs={"rows": 3}), max_length=1000)

    def changes(self) -> dict:
        data = self.cleaned_data
        out = {}
        if data.get("date") or data.get("start_time") or data.get("end_time"):
            out["date"] = data["date"].isoformat() if data.get("date") else None
            out["start_time"] = data["start_time"].strftime("%H:%M") if data.get("start_time") else None
            out["end_time"] = data["end_time"].strftime("%H:%M") if data.get("end_time") else None
        for key in ("venue_name", "area", "address", "map_url", "capacity"):
            if data.get(key):
                out[key] = data[key]
        if data.get("cancel"):
            out["cancel"] = True
        return out

    def clean_map_url(self):
        return clean_map_url(self.cleaned_data.get("map_url"))

    def clean(self):
        data = super().clean()
        if not self.errors and not self.changes():
            raise forms.ValidationError("অন্তত একটা পরিবর্তন লিখুন।")
        return data


class ConcernForm(forms.Form):
    message = forms.CharField(
        label="কী হয়েছে, বা কোন ব্যাপারে আপনার অস্বস্তি",
        widget=forms.Textarea(attrs={"rows": 6}),
        max_length=5000,
        help_text="এই বার্তা যাবে শুধু উইকিমিডিয়া বাংলাদেশের নিরাপত্তা দেখভালকারী আর সুপার অ্যাডমিনদের কাছে।",
    )
