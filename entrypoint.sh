set -e
python manage.py migrate --noinput
python manage.py ensure_superuser
python manage.py collectstatic --noinput
exec gunicorn config.wsgi -b 0.0.0.0:8000 -w "${GUNICORN_WORKERS:-3}"
