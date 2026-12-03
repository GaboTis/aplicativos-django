#!/bin/sh
set -e

echo "▶ Migraciones"
python manage.py migrate --noinput

echo "▶ Admin inicial y grupos de módulos"
python manage.py crear_admin_inicial

echo "▶ Estáticos"
python manage.py collectstatic --noinput

exec "$@"
