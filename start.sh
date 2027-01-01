#!/bin/sh
cd "$(dirname "$0")" || exit 1
docker info >/dev/null 2>&1 || { echo "Start Docker Desktop first, then run this again."; exit 1; }
if [ ! -f .env ]; then
  if docker volume inspect auto-service-centre_pgdata >/dev/null 2>&1; then
    echo "Old data exists but .env is missing. Copy your old .env into this folder and run again."; exit 1
  fi
  rand() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }
  LOGIN=$(rand 12)
  sed -e "s/^DJANGO_SECRET_KEY=.*/DJANGO_SECRET_KEY=$(rand 50)/" \
      -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(rand 24)/" \
      -e "s/^DJANGO_SUPERUSER_PASSWORD=.*/DJANGO_SUPERUSER_PASSWORD=$LOGIN/" .env.example > .env
  echo "Your login -> username: admin  password: $LOGIN  (also saved in .env)"
fi
docker compose up -d --build && echo "Open http://localhost:8000"
