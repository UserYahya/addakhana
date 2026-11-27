"""Encrypted database backups (ToolsDB has no offline backups of its own).

    python manage.py backup                 # write a new encrypted backup, prune old ones
    python manage.py backup --restore FILE  # restore into an EMPTY, migrated database

The dump is made with Django's serializer (no mysqldump needed in the image) and
encrypted with BACKUP_KEY (a Fernet key kept in `toolforge envvars`, separate from
FIELD_ENCRYPTION_KEY). Files go to BACKUP_DIR (default: $TOOL_DATA_DIR/backups), mode 600.
"""
import gzip
import io
import os
from datetime import datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

EXCLUDE = ["contenttypes", "auth.permission", "sessions", "admin.logentry", "django_q"]


class Command(BaseCommand):
    help = "Write (or restore) an encrypted backup of the database."

    def add_arguments(self, parser):
        parser.add_argument("--restore", metavar="FILE")
        parser.add_argument("--keep-days", type=int, default=14)

    def handle(self, *args, **options):
        key = os.environ.get("BACKUP_KEY")
        if not key:
            raise CommandError("Set BACKUP_KEY (a Fernet key) first.")
        fernet = Fernet(key.encode())
        default_home = Path(os.environ.get("TOOL_DATA_DIR") or Path.home())  # Toolforge sets TOOL_DATA_DIR to the tool's home
        directory = Path(os.environ.get("BACKUP_DIR") or default_home / "backups")
        if options["restore"]:
            return self._restore(fernet, Path(options["restore"]))
        directory.mkdir(parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
        buffer = io.StringIO()
        call_command("dumpdata", exclude=EXCLUDE, natural_foreign=True, stdout=buffer)
        payload = fernet.encrypt(gzip.compress(buffer.getvalue().encode("utf-8")))
        name = directory / f"addakhana-{datetime.now():%Y%m%d-%H%M%S}.json.gz.enc"
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        cutoff = datetime.now() - timedelta(days=options["keep_days"])
        removed = 0
        for old in directory.glob("addakhana-*.json.gz.enc"):
            if datetime.fromtimestamp(old.stat().st_mtime) < cutoff:
                old.unlink()
                removed += 1
        from apps.core.models import Heartbeat
        from django.utils import timezone

        Heartbeat.objects.update_or_create(name="backup", defaults={"last_at": timezone.now(), "info": {"file": name.name, "bytes": len(payload), "pruned": removed}})
        self.stdout.write(self.style.SUCCESS(f"Backup written: {name} ({len(payload)} bytes), {removed} old file(s) removed."))

    def _restore(self, fernet, path: Path):
        data = gzip.decompress(fernet.decrypt(path.read_bytes()))
        tmp = path.with_suffix(".restore.json")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        try:
            call_command("loaddata", str(tmp))
        finally:
            tmp.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS(f"Restored from {path}."))
