from django import forms

from apps.notify.sms import InvalidPhone, normalize_bd_phone

from .models import User


class AvatarForm(forms.Form):
    source = forms.CharField(
        required=False,
        max_length=1000,
        label="কমন্সের ছবির লিংক বা ফাইলের নাম",
        help_text="কমন্সে ছবির পাতার লিংকটা কপি করে দিন, অথবা শুধু ফাইলের নাম, যেমন File:আমার ছবি.jpg",
        widget=forms.TextInput(attrs={"inputmode": "url", "autocomplete": "off", "placeholder": "https://commons.wikimedia.org/wiki/File:…", "data-avatar-source": ""}),
    )
    x = forms.IntegerField(min_value=0, max_value=100, initial=50, label="ডানে-বাঁয়ে", widget=forms.NumberInput(attrs={"type": "range", "data-avatar-x": ""}))
    y = forms.IntegerField(min_value=0, max_value=100, initial=50, label="ওপরে-নিচে", widget=forms.NumberInput(attrs={"type": "range", "data-avatar-y": ""}))
    zoom = forms.IntegerField(min_value=100, max_value=300, initial=100, label="কাছে আনুন", widget=forms.NumberInput(attrs={"type": "range", "step": "5", "data-avatar-zoom": ""}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.photo = None
        if user is not None and not self.is_bound:
            self.initial.update({"source": user.avatar_file, "x": user.avatar_x, "y": user.avatar_y, "zoom": user.avatar_zoom})

    def clean_source(self):
        from .commons import CommonsError, file_title, lookup

        value = (self.cleaned_data.get("source") or "").strip()
        if not value:
            return ""
        title = file_title(value)
        if not title:
            raise forms.ValidationError(CommonsError("link").message)
        user = self.user
        if user is not None and user.avatar_url and title == user.avatar_file:
            self.photo = {"title": title, "thumb": user.avatar_url, "ratio": user.avatar_ratio}
            return title
        try:
            self.photo = lookup(title)
        except CommonsError as exc:
            raise forms.ValidationError(exc.message) from None
        return self.photo["title"]


class ProfileForm(forms.ModelForm):
    email_override = forms.EmailField(
        required=False,
        label="অন্য ইমেইল ঠিকানা (ঐচ্ছিক)",
        help_text="ফাঁকা রাখলে উইকি অ্যাকাউন্টের ইমেইলেই চিঠি যাবে। নতুন ঠিকানা নিশ্চিত করার পর থেকে সেটা ব্যবহার হবে।",
    )
    phone = forms.CharField(
        required=False,
        label="মোবাইল নম্বর (ঐচ্ছিক)",
        help_text="যেমন ০১৭১২৩৪৫৬৭৮। শুধু আয়োজনের জরুরি খবর SMS-এ জানাতে।",
        max_length=20,
    )
    agree = forms.BooleanField(
        required=True,
        label="আমি উইকিমিডিয়ার আচরণবিধি (UCoC), ফ্রেন্ডলি স্পেস পলিসি আর আঞ্চলিক সম্প্রদায়ের আচরণবিধি মেনে চলব; আড্ডাখানার গোপনীয়তা নীতিও পড়েছি।",
    )

    class Meta:
        model = User
        fields = [
            "display_name", "photo_consent",
            "notify_new_email", "notify_new_sms", "notify_updates_email", "notify_updates_sms",
        ]
        widgets = {"photo_consent": forms.RadioSelect}
        labels = {"photo_consent": "আয়োজনে আপনার ছবি তোলা যাবে?"}
        help_texts = {"display_name": "তালিকায় যে নামে আপনাকে দেখাবে, যেমন রাফিয়া সুলতানা। ফাঁকা রাখলে ব্যবহারকারী নামই দেখাবে।"}

    def __init__(self, *args, site=None, onboarding=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.site = site
        user = self.instance
        self.initial.setdefault("email_override", user.email_override)
        if user.phone:
            self.initial.setdefault("phone", "0" + user.phone[3:])
        if not onboarding:
            self.fields.pop("agree")
        if site is not None:
            if not site.feature_display_name:
                self.fields.pop("display_name")
            if not site.feature_email_override:
                self.fields.pop("email_override")
            if not site.feature_phone:
                for name in ("phone", "notify_new_sms", "notify_updates_sms"):
                    self.fields.pop(name)
            if not site.feature_photo_consent:
                self.fields.pop("photo_consent")
            elif onboarding:
                self.fields["photo_consent"].required = True
        if "photo_consent" in self.fields:
            self.fields["photo_consent"].choices = [c for c in self.fields["photo_consent"].choices if c[0]]

    def clean_phone(self):
        value = self.cleaned_data.get("phone", "").strip()
        if not value:
            return ""
        try:
            return normalize_bd_phone(value)
        except InvalidPhone:
            raise forms.ValidationError("বাংলাদেশের মোবাইল নম্বর লিখুন, যেমন ০১৭১২৩৪৫৬৭৮।") from None

    def clean_email_override(self):
        value = (self.cleaned_data.get("email_override") or "").strip().lower()
        if value and value == (self.instance.wiki_email or "").lower():
            return ""
        return value


class OtpForm(forms.Form):
    code = forms.CharField(label="SMS-এ আসা ৬ অঙ্কের কোড", max_length=6, min_length=6)


class DevLoginForm(forms.Form):
    username = forms.CharField(label="ব্যবহারকারী নাম", max_length=255)
    superadmin = forms.BooleanField(required=False, label="সুপার অ্যাডমিন হিসেবে")


class DeleteAccountForm(forms.Form):
    confirm = forms.CharField(label="নিশ্চিত করতে আপনার ব্যবহারকারী নামটা লিখুন", max_length=255)
