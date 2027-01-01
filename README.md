# Auto Service Centre (core version)

## Run
    cp .env.example .env      # change the secrets
    docker compose up -d --build
    docker compose exec web python manage.py createsuperuser
    docker compose exec web python manage.py test
Open http://localhost:8000. Logs: `docker compose logs -f`. Stop: `docker compose down`.
`docker compose down -v` deletes the database volume.

## Billing
Add materials, then opening stock under Stock transactions. Add customer and vehicle.
Save an invoice with its items, then select it in the list and run "Issue selected invoices".
Issued invoices are locked.

## Backup and restore
    docker compose exec -T db pg_dump -U autoservice -Fc autoservice > backup_$(date +%F).dump
    docker compose exec -T db pg_restore -U autoservice -d autoservice --clean --if-exists < backup_YYYY-MM-DD.dump
Keep copies off this machine, and verify by opening recent invoices after a restore.

## Not included yet
Payments, invoice PDF, job cards, service catalogue, dashboard, reports, business settings screen,
custom Bootstrap/jQuery screens, cancellation and credit notes.
