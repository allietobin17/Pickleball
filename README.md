# Rally Pickleball

A Django website for private pickleball leagues and tournaments. It uses
Django authentication, Bootstrap 4, and PostgreSQL in production.

## Run locally

1. Install the packages:

   ```text
   python -m pip install -r requirements.txt
   ```

2. Create the local database tables:

   ```text
   python manage.py migrate
   ```

3. Create an administrator interactively. Django prompts for a username and
   password; credentials are not stored in the source code:

   ```text
   python manage.py createsuperuser
   ```

4. Start the website:

   ```text
   python manage.py runserver 127.0.0.1:8011
   ```

   Open `http://127.0.0.1:8011/`. Sign in at `/users/login/`; the Django admin
   panel is at `/admin/`.

New accounts created through the registration page are standard player
accounts. Only a Django superuser can create a league. Superusers can create,
edit, and delete league records through `/admin/`.

## Main features

- Player signup, login, and private league membership.
- Skill levels: beginner, intermediate, and advanced.
- Divisions: women's, men's, mixed, and scrambled doubles.
- Private join codes and QR codes for each league.
- Random team pairing, organizer-selected games per team, up to 16 weeks, and up to 8 courts.
- Match schedules with weekly dates, rounds, court assignments, and start times.
- One-time final score entry, organizer score locking, and optional deadline.
- Team wins, losses, points, and point-differential standings.
- Optional single-elimination playoff bracket.
- Separate spectator code and QR scoreboard that does not expose player accounts.
- Co-admins with league management access.

Run the test suite with:

```text
python manage.py test
```

## Render deployment

The existing Render service and website URL can be kept. The checked-in
`render.yaml` already declares `DATABASE_URL`, and `start.sh` runs migrations
and collects static files before starting Gunicorn. The app now refuses to
start in production or on Render without `DATABASE_URL`; production will not
silently use SQLite.

### Connect a persistent PostgreSQL database

1. **Back up any existing SQLite data before changing the service.** Follow
   [Transferring existing data](#transferring-existing-data) below. Do not
   deploy the new configuration until you have a backup if that data matters.
2. In Render, create a PostgreSQL database in the same region as the existing
   web service. Choose a plan whose retention and backup terms meet your
   needs; check the current plan limits rather than assuming a free database
   is permanent.
3. Copy the database's **Internal Database URL** from its connection details.
   In the existing web service's **Environment** settings, set `DATABASE_URL`
   to that URL. Keep it secret. Also ensure `DJANGO_SECRET_KEY` is a generated,
   private value and `DJANGO_DEBUG` is `False`.
4. Leave the existing web service and its URL in place. Deploy this code to
   that service. `bash start.sh` applies non-destructive Django migrations
   (`migrate --noinput`), collects static files, and starts the web app.
5. Confirm the deployment is healthy, then verify registration and sign-in.
   Accounts and league data will persist across service restarts and
   redeployments as long as the PostgreSQL database remains active and is not
   deleted.

Do not set `DATABASE_URL` to a SQLite file or run `flush`, drop tables, or
delete the database as part of deployment. The existing dependencies already
include `dj-database-url` and the PostgreSQL driver.

### Transferring existing data

Export the old database before the web service switches to PostgreSQL. If the
old SQLite database file is available locally, run this from the project
directory. If it is only on the deployed service, export it there before
deploying. With Render Shell, run the same `dumpdata` command there, writing
to a temporary path such as `/tmp/pickleball-backup.json`, then securely
transfer that file to your machine. For a small fixture, you can display it
in the private Shell session and save the complete output locally; for a
large fixture, use a private transfer location accessible from both
environments. The fixture
contains account details and password hashes: keep it outside GitHub, store
it securely, and remove it after verifying the transfer.

```text
python manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --exclude sessions --output C:\secure\pickleball-backup.json
```

Create the PostgreSQL database and make its URL available as `DATABASE_URL`
on your machine without saving it in the repository. Then, from the project
directory, run migrations and load the fixture:

```text
python manage.py migrate
python manage.py loaddata C:\secure\pickleball-backup.json
python manage.py sqlsequencereset auth MainApp | python manage.py dbshell
```

For local commands connecting to Render PostgreSQL, set `DJANGO_DEBUG=False`
and a temporary local `DJANGO_SECRET_KEY` as well; Django requires a secret
key in production mode. Use the database provider's **External Database URL**
from your machine (the Render internal URL is for services inside Render).
Once loading and verification are complete, set the web service's
`DATABASE_URL` to its **Internal Database URL** and deploy. If the existing
SQLite data is not accessible or could not be exported, it cannot be
transferred by the deployment itself; do not switch until you have recovered
or explicitly decided you no longer need it.

### Create the production administrator

After the PostgreSQL-backed service is deployed:

- If your Render plan provides the service Shell, open it and run
  `python manage.py createsuperuser`. Enter the username, email, and a strong,
  unique password at the prompts.
- If Shell is unavailable, run the same command from a trusted machine with
  the PostgreSQL **External Database URL** in `DATABASE_URL`. Set
  `DJANGO_DEBUG=False` and a temporary `DJANGO_SECRET_KEY` for that local
  command invocation. Do not paste credentials into source files, commit
  them, or share the external URL. Clear the environment variables when done.
  This requires the database provider to allow your machine's connection.

  In PowerShell, you can prompt for the external URL without putting it in the
  command itself:

  ```powershell
  $env:DATABASE_URL = Read-Host "External Database URL"
  $env:DJANGO_DEBUG = "False"
  $env:DJANGO_SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
  python manage.py createsuperuser
  Remove-Item Env:DATABASE_URL, Env:DJANGO_DEBUG, Env:DJANGO_SECRET_KEY
  ```

If you transferred an account that is already a superuser, use
`python manage.py changepassword <username>` instead of creating a duplicate.
The administrator can sign in through the existing `/users/login/` page and
open `/admin/` or use the Admin link in the navigation. The same existing
website URL remains in use.
