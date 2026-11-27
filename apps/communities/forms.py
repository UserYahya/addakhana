from django import forms

from .models import Community


class CommunityForm(forms.ModelForm):
    class Meta:
        model = Community
        fields = [
            "name", "short_name", "name_en", "slug", "kind", "status", "division", "district",
            "wiki_page", "commons_category", "sms_monthly_quota", "proposals_enabled",
        ]
        help_texts = {"slug": "ঠিকানায় ব্যবহৃত ইংরেজি নাম, যেমন dhaka"}


class AddMembersForm(forms.Form):
    usernames = forms.CharField(
        label="ব্যবহারকারী নাম",
        help_text="প্রতি লাইনে একটি উইকিমিডিয়া ব্যবহারকারী নাম (সর্বোচ্চ ১০০টি)।",
        widget=forms.Textarea(attrs={"rows": 8, "placeholder": "Example\nAnother user"}),
    )


class ImportFromPageForm(forms.Form):
    title = forms.CharField(
        label="উইকি পাতার নাম",
        help_text="যেমন: কার্যক্রম:ঢাকা উইকিমিডিয়া মিটআপ, অক্টোবর ২০২৬। পাতার {{অংশগ্রহণকারী}} তালিকা থেকে নাম নেওয়া হবে।",
        max_length=255,
    )


class RoleForm(forms.Form):
    username = forms.CharField(label="ব্যবহারকারী নাম", max_length=255)
    role = forms.ChoiceField(label="দায়িত্ব", choices=[("deputy", "সহ-সমন্বয়ক"), ("chief", "প্রধান সমন্বয়ক")])


class JoinRequestForm(forms.Form):
    message = forms.CharField(
        required=False,
        label="সমন্বয়কদের কিছু বলতে চাইলে (ঐচ্ছিক)",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "যেমন: আমি মিরপুরে থাকি, দুই বছর ধরে বাংলা উইকিপিডিয়ায় লিখছি।"}),
        max_length=1000,
    )
