from django.core.management.base import BaseCommand
from django_q.models import Schedule


class Command(BaseCommand):
    help = "Create the periodic schedule (one 'tick' every 10 minutes). Safe to run on every deploy."

    def handle(self, *args, **options):
        Schedule.objects.update_or_create(
            name="addakhana-tick",
            defaults={"func": "apps.core.tasks.tick", "schedule_type": Schedule.MINUTES, "minutes": 10, "repeats": -1},
        )
        self.stdout.write(self.style.SUCCESS("Schedule 'addakhana-tick' is set (every 10 minutes)."))
