# Auto Service Centre (Django version)

## 1. What you need
- Docker Desktop (Windows or Mac), or Docker Engine with the Compose plugin (Linux), running
- Internet connection
- Ports 8000 and 5433 free

Python and PostgreSQL are **not** needed.

## 2. Install (first time)
1. Unzip `auto-service-centre.zip` into your home folder. On Mac, avoid Downloads, Desktop and Documents.
2. Start the app:
   - **Mac / Linux:** open a terminal in the folder and run `sh start.sh`
   - **Windows:** double-click `start.bat`
3. Note the `admin` password shown. It is also saved in the `.env` file.
4. Open http://localhost:8000 and sign in.

The first start takes a few minutes.

## 3. Add your garage details
Edit these lines in `.env`, then run the start command again:

    BUSINESS_NAME=Your garage name
    BUSINESS_ADDRESS=Your address
    BUSINESS_PHONE=Your phone
    BUSINESS_GSTIN=Your GSTIN
    BUSINESS_STATE_CODE=33

## 4. First bill
1. **Stock management** > Add material
2. **Customers and vehicles** > Add vehicle
3. **Create billing** > choose vehicle, add items, Preview, Issue invoice
4. Download the PDF

## 5. Daily use
Run these inside the project folder.

| Task | Command |
|---|---|
| Start | `sh start.sh` (Windows: `start.bat`) |
| Stop | `docker compose down` |
| Status | `docker compose ps` |
| Error logs | `docker compose logs --tail=20 web` |

**Warning:** `docker compose down -v` permanently deletes all data.

## 6. Backup, update, restore
Backup (Mac / Linux, app running):

    docker compose exec -T db pg_dump -U autoservice -Fc autoservice > ~/autoservice_backup.dump

Update: back up, unzip the new ZIP over the same folder (keep `.env` and the folder name), then start the app.

Restore (replaces current data):

    docker compose cp ~/autoservice_backup.dump db:/tmp/backup.dump
    docker compose exec db pg_restore -U autoservice -d autoservice --clean --if-exists /tmp/backup.dump

## 7. Common problems
| Message | Fix |
|---|---|
| `Start Docker Desktop first` | Open Docker Desktop, wait, try again |
| `password authentication failed` | Run `docker compose exec db psql -U autoservice -d autoservice -c '\password autoservice'`, enter the `POSTGRES_PASSWORD` from `.env`, then start again |
| `operation not permitted` (Mac) | Move the folder to your home folder, or allow Terminal under Privacy & Security > Full Disk Access |
| `Old data exists but .env is missing` | Copy your old `.env` into the folder |

## 8. Database tool (optional)
Host `localhost`, port `5433`, database and user `autoservice`, password: `POSTGRES_PASSWORD` in `.env`.
