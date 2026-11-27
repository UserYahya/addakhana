from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

COMMUNITIES = [
    # name, short, english, slug, kind, status, division, district
    ("ঢাকা উইকিমিডিয়া সম্প্রদায়", "ঢাকা", "Dhaka Wikimedia Community", "dhaka", "regional", "approved", "ঢাকা", "ঢাকা"),
    ("চট্টগ্রাম উইকিমিডিয়া সম্প্রদায়", "চট্টগ্রাম", "Chattogram Wikimedia Community", "chattogram", "regional", "approved", "চট্টগ্রাম", "চট্টগ্রাম"),
    ("কুমিল্লা উইকিমিডিয়া সম্প্রদায়", "কুমিল্লা", "Cumilla Wikimedia Community", "cumilla", "regional", "approved", "চট্টগ্রাম", "কুমিল্লা"),
    ("চাঁদপুর উইকিমিডিয়া সম্প্রদায়", "চাঁদপুর", "Chandpur Wikimedia Community", "chandpur", "regional", "approved", "চট্টগ্রাম", "চাঁদপুর"),
    ("ময়মনসিংহ উইকিমিডিয়া সম্প্রদায়", "ময়মনসিংহ", "Mymensingh Wikimedia Community", "mymensingh", "regional", "approved", "ময়মনসিংহ", "ময়মনসিংহ"),
    ("রাজশাহী উইকিমিডিয়া সম্প্রদায়", "রাজশাহী", "Rajshahi Wikimedia Community", "rajshahi", "regional", "approved", "রাজশাহী", "রাজশাহী"),
    ("খুলনা উইকিমিডিয়া সম্প্রদায়", "খুলনা", "Khulna Wikimedia Community", "khulna", "regional", "proposed", "খুলনা", "খুলনা"),
    ("গাজীপুর উইকিমিডিয়া সম্প্রদায়", "গাজীপুর", "Gazipur Wikimedia Community", "gazipur", "regional", "proposed", "ঢাকা", "গাজীপুর"),
    ("নেত্রকোণা উইকিমিডিয়া সম্প্রদায়", "নেত্রকোণা", "Netrokona Wikimedia Community", "netrokona", "regional", "proposed", "ময়মনসিংহ", "নেত্রকোণা"),
    ("বরিশাল উইকিমিডিয়া সম্প্রদায়", "বরিশাল", "Barishal Wikimedia Community", "barishal", "regional", "proposed", "বরিশাল", "বরিশাল"),
    ("সিলেট উইকিমিডিয়া সম্প্রদায়", "সিলেট", "Sylhet Wikimedia Community", "sylhet", "regional", "proposed", "সিলেট", "সিলেট"),
    ("সাঁওতালি উইকিমিডিয়া সম্প্রদায়, বাংলাদেশ", "সাঁওতালি", "Santali Wikimedia Community, Bangladesh", "santali", "language", "proposed", "", ""),
]

# Fictional people for local demos only.
DEMO_USERS = [
    ("Sadia.Islam", "সাদিয়া ইসলাম", "chief", "ask"),
    ("Nusrat J", "নুসরাত জাহান", "deputy", "yes"),
    ("Rafiya S.", "রাফিয়া সুলতানা", None, "ask"),
    ("Tanvir.bd", "তানভীর আহমেদ", None, "yes"),
    ("Priyanka Chakma", "প্রিয়াঙ্কা চাকমা", None, "no"),
    ("Sakib.hasan", "সাকিব হাসান", None, "yes"),
    ("Moumita Das", "মৌমিতা দাস", None, "no"),
    ("Zubair.H", "জুবায়ের হোসেন", None, "ask"),
]


class Command(BaseCommand):
    help = "Create the WMBD communities; with --demo (development only) also fictional users and events."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Add fictional demo users and events (DEBUG only)")

    def handle(self, *args, **options):
        from apps.communities.models import Community

        for name, short, en, slug, kind, status, division, district in COMMUNITIES:
            Community.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "short_name": short,
                    "name_en": en,
                    "kind": kind,
                    "status": status,
                    "division": division,
                    "district": district,
                    "wiki_page": name.split(",")[0] if kind == "regional" else name,
                },
            )
        self.stdout.write(self.style.SUCCESS(f"{len(COMMUNITIES)} communities ready."))
        if options["demo"]:
            if not settings.DEBUG:
                raise CommandError("--demo is for local development only (DJANGO_DEBUG=1).")
            self._demo()

    def _demo(self):
        from apps.accounts.models import User
        from apps.communities.models import Community, CommunityRole, Membership
        from apps.core.models import SiteSettings
        from apps.events.models import QUESTION_PRESETS, Event, EventQuestion, NoteRevision, Registration, Venue

        site = SiteSettings.get()
        for flag in ("feature_phone", "feature_display_name", "feature_photo_consent", "feature_questions", "feature_email_override"):
            setattr(site, flag, True)
        site.sms_provider = SiteSettings.SmsProvider.CONSOLE
        site.safety_contact_email = "safety@example.org"
        site.save()

        dhaka = Community.objects.get(slug="dhaka")
        gazipur = Community.objects.get(slug="gazipur")
        admin, _ = User.objects.get_or_create(username="Demo Admin", defaults={"wiki_email": "admin@example.org"})
        admin.is_superuser = admin.is_staff = True
        admin.agreements_version = site.agreements_version
        admin.save()

        people = {}
        for i, (username, name, role, consent) in enumerate(DEMO_USERS):
            user, _ = User.objects.get_or_create(username=username, defaults={"wiki_email": f"user{i}@example.org"})
            user.display_name = name
            user.photo_consent = consent
            user.agreements_version = site.agreements_version
            user.global_editcount = 120 + i * 173
            user.global_registration = timezone.now() - timedelta(days=400 + i * 90)
            user.phone = f"88017{i:08d}"
            user.save()
            Membership.objects.get_or_create(community=dhaka, user=user)
            if role:
                CommunityRole.objects.get_or_create(community=dhaka, user=user, defaults={"role": role})
            people[username] = user

        venue, _ = Venue.objects.get_or_create(
            community=dhaka,
            name="উইকিমিডিয়া বাংলাদেশ কার্যালয়",
            defaults={"area": "মিরপুর-১", "district": "ঢাকা", "division": "ঢাকা"},
        )
        now = timezone.localtime()
        start = (now + timedelta(days=15)).replace(hour=15, minute=0, second=0, microsecond=0)
        meetup, created = Event.objects.get_or_create(
            title=f"ঢাকা উইকিমিডিয়া মিটআপ (ডেমো)",
            defaults={
                "community": dhaka,
                "kind": Event.Kind.MEETUP,
                "start_at": start,
                "end_at": start + timedelta(hours=3),
                "venue": venue,
                "venue_name": venue.name,
                "area": venue.area,
                "district": "ঢাকা",
                "division": "ঢাকা",
                "capacity": 30,
                "agenda": "উইকিপিডিয়ানদের মধ্যে কুশলাদি বিনিময়\nউইকিস্কলার ২০২৭-এর প্রস্তুতি\nসম্প্রদায়ের কর্ম-পরিকল্পনা ও সিদ্ধান্ত গ্রহণ",
                "status": Event.Status.PUBLISHED,
                "published_at": timezone.now(),
                "created_by": people["Sadia.Islam"],
            },
        )
        if created:
            meetup.contacts.add(people["Sadia.Islam"], people["Nusrat J"])
            EventQuestion.objects.create(event=meetup, order=0, **QUESTION_PRESETS["diet"])
            EventQuestion.objects.create(event=meetup, order=1, **QUESTION_PRESETS["first_time"])
            for username in ("Sadia.Islam", "Nusrat J", "Tanvir.bd", "Moumita Das"):
                Registration.objects.create(event=meetup, user=people[username], status="confirmed", photo_consent=people[username].photo_consent)

        walk_start = (now + timedelta(days=22)).replace(hour=8, minute=0, second=0, microsecond=0)
        proposal, created = Event.objects.get_or_create(
            title="ফটোওয়াক: পুরান ঢাকার স্থাপত্য (ডেমো)",
            defaults={
                "community": dhaka,
                "kind": Event.Kind.PHOTOWALK,
                "start_at": walk_start,
                "end_at": walk_start + timedelta(hours=3),
                "venue_name": "আহসান মঞ্জিলের প্রধান ফটক",
                "area": "পুরান ঢাকা",
                "district": "ঢাকা",
                "division": "ঢাকা",
                "capacity": 15,
                "intro": "পুরান ঢাকার মুঘল ও ঔপনিবেশিক আমলের স্থাপনার ছবি তুলে উইকিমিডিয়া কমন্সে আপলোড করা হবে।",
                "agenda": "আহসান মঞ্জিল থেকে যাত্রা শুরু\nতারা মসজিদ ও আশপাশের স্থাপনা\nকমন্সে আপলোড নিয়ে আলোচনা",
                "status": Event.Status.PROPOSED,
                "proposed_by": people["Tanvir.bd"],
                "created_by": people["Tanvir.bd"],
            },
        )
        if created:
            proposal.co_organisers.add(gazipur)

        past_start = (now - timedelta(days=3)).replace(hour=15, minute=0, second=0, microsecond=0)
        past, created = Event.objects.get_or_create(
            title="ঢাকা উইকিমিডিয়া আড্ডা (ডেমো, শেষ হয়েছে)",
            defaults={
                "community": dhaka,
                "kind": Event.Kind.MEETUP,
                "start_at": past_start,
                "end_at": past_start + timedelta(hours=3),
                "venue": venue,
                "venue_name": venue.name,
                "area": venue.area,
                "district": "ঢাকা",
                "division": "ঢাকা",
                "status": Event.Status.CONCLUDED,
                "published_at": past_start - timedelta(days=10),
                "concluded_at": past_start + timedelta(hours=3),
                "wiki_title": "কার্যক্রম:ঢাকা উইকিমিডিয়া আড্ডা (ডেমো)",
                "created_by": people["Sadia.Islam"],
            },
        )
        if created:
            past.contacts.add(people["Sadia.Islam"])
            for username in ("Sadia.Islam", "Nusrat J", "Rafiya S.", "Tanvir.bd", "Priyanka Chakma"):
                Registration.objects.create(
                    event=past,
                    user=people[username],
                    status="confirmed",
                    attended=username != "Priyanka Chakma",
                    checked_in_at=past_start + timedelta(minutes=10),
                    publish_name=username != "Tanvir.bd",
                    photo_consent=people[username].photo_consent,
                )
            NoteRevision.objects.create(
                event=past,
                author=people["Nusrat J"],
                body="উইকিস্কলার ২০২৭-এর স্বেচ্ছাসেবক তালিকা জানুয়ারির প্রথম সপ্তাহে চূড়ান্ত হবে।\nপরবর্তী মিটআপ জানুয়ারির দ্বিতীয় শনিবার।",
            )
        self.stdout.write(self.style.SUCCESS("Demo data ready. Log in at /accounts/dev-login/ as 'Demo Admin', 'Sadia.Islam' or 'Rafiya S.'."))
