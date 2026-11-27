#!/usr/bin/env bash
# Local development server (DEBUG on, console email/SMS, dev login enabled).
set -e
cd "$(dirname "$0")/.."
export DJANGO_DEBUG=1
.venv/bin/python manage.py migrate -v 0
.venv/bin/python manage.py createcachetable
exec .venv/bin/python manage.py runserver 127.0.0.1:${PORT:-8000}
