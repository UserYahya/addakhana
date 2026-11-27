web: gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 3 --timeout 60 --access-logfile - addakhana.wsgi
worker: python manage.py qcluster
migrate: python manage.py migrate --noinput && python manage.py createcachetable && python manage.py setup_schedules
backup: python manage.py backup
