# আড্ডাখানা (Addakhana)

Invite-only event management for the regional communities of Wikimedia Bangladesh.

Members log in with their Wikimedia account and see only their own communities' events. Venue and exact time are shown only after registering, and never on the public wiki page before the event. Coordinators create events, manage members, ask registration questions, take attendance with QR codes, and send email (Brevo or the Toolforge relay) or SMS (MiM). After the event, the tool prepares the on-wiki page update, and a person reviews the diff and publishes it from their own account. There is no bot.

The full design is in [PLAN.md](PLAN.md), and the approved mockups are in [design/mockups/](design/mockups/).

## Stack

- Django 5.2, server-rendered.
- Wikimedia Codex 2.8 CSS-only components and design tokens, vendored in `static/vendor/codex`.
- django-q2 background worker using the database as its queue, so there is no Redis.
- MariaDB (ToolsDB) on Toolforge, SQLite locally.

## Run it locally

```bash
python3 -m venv --system-site-packages .venv   # or a normal venv with pip
.venv/bin/python -m pip install -r requirements-dev.txt
export DJANGO_DEBUG=1
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createcachetable
.venv/bin/python manage.py seed --demo          # 12 WMBD communities + fictional demo people and events
.venv/bin/python manage.py runserver
```

Open http://localhost:8000.

- With `DJANGO_DEBUG=1` there is a **development login** at `/accounts/dev-login/` that skips OAuth. Use it as `Demo Admin` (super admin), `Sadia.Islam` (chief coordinator, Dhaka), `Rafiya S.` (member) or `Tanvir.bd` (member with a proposal).
- In development, email and SMS go to the console. Background tasks run inline because `Q_SYNC` defaults to on when DEBUG is set.

Run the tests:

```bash
.venv/bin/python -m pytest
```

## Configuration (environment variables)

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required in production |
| `FIELD_ENCRYPTION_KEY` | Fernet key for phone numbers, sensitive answers and provider credentials. **Required in production; never change it without re-encrypting.** |
| `BACKUP_KEY` | Separate Fernet key for the nightly encrypted backups |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | For example `addakhana.toolforge.org` and `https://addakhana.toolforge.org` |
| `TOOL_URL` | Public base URL, used in emails, SMS and wiki pages |
| `OAUTH_LOGIN_CLIENT_ID` / `_SECRET` | The "identity + email" OAuth 2.0 consumer (approved automatically) |
| `OAUTH_PUBLISH_CLIENT_ID` / `_SECRET` | The "edit pages" OAuth 2.0 consumer (needs review) |
| `BREVO_WEBHOOK_TOKEN` | Secret path segment for Brevo's delivery webhook (`/hooks/brevo/<token>/`) |
| `TOOL_TOOLSDB_USER` / `TOOL_TOOLSDB_PASSWORD` | ToolsDB credentials. Their presence switches the database to MariaDB. |
| `TOOL_CONTACT` | Contact URL or email for the User-Agent string |
| `SOURCE_URL` | Public repository URL, linked as "সোর্স কোড" in the footer |

Generate a Fernet key with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Email and SMS providers, feature switches and wiki template names are set by super admins in the app, at **সুপার অ্যাডমিন → সেটিংস**, not in the environment.

## Personal data switches

Toolforge allows tools to keep only OAuth usernames and emails unless the Cloud Services administrators grant an exception (PLAN.md §17). Until then, keep these switches **off** in production:

- phone and SMS
- other email address
- display name
- photo consent
- registration questions

The tool works without them.

## Deploying to Toolforge

See [docs/runbook.md](docs/runbook.md).

## Licence

GPL-3.0-or-later (see [LICENSE](LICENSE)). Codex is GPL-2.0-or-later and Codex icons are MIT; see `static/vendor/codex/`.
