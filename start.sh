#!/usr/bin/env bash
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec gunicorn pickleball_project.wsgi:application --bind "0.0.0.0:${PORT:-10000}"
