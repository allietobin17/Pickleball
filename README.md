# Rally Pickleball

A class-project Django website for private pickleball leagues and tournaments.
It follows the course examples: separate project and app URL files, function
views, models, `ModelForm`s, template inheritance, Django authentication, and
Bootstrap 4.

## Run locally

1. Install the packages:

   ```text
   python -m pip install -r requirements.txt
   ```

2. Create the database tables:

   ```text
   python manage.py migrate
   ```

3. Create the local class-project administrator:

   ```text
   python manage.py create_class_admin
   ```

   Enter `admin` for the username and `mypassword` for the password when
   prompted. This command works only with `DEBUG=True`, and the account is
   intended only for local class demonstrations. Do not use this password on a
   public website.

4. Start the website:

   ```text
   python manage.py runserver 127.0.0.1:8011
   ```

   Open `http://127.0.0.1:8011/`. The admin site is at
   `http://127.0.0.1:8011/admin/`.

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

To run the tests:

```text
python manage.py test
```

## Deploy on Render

The Render startup script runs database migrations, collects static files, and
starts Gunicorn. The included `render.yaml` uses `bash start.sh`; if configuring
the existing Render service manually, set its Start Command to `bash start.sh`
instead of `./start.sh`.

Create a Render PostgreSQL database and set the web service's `DATABASE_URL` to
its **Internal Database URL**. Without this setting, the app uses local SQLite,
which is not persistent across Render deployments. Set `DJANGO_SECRET_KEY` (or
`SECRET_KEY`) to a generated secret. Set `DJANGO_DEBUG` to `False` in the Render dashboard; it also
defaults to `False` when Render provides `RENDER_EXTERNAL_HOSTNAME`. That
hostname is added to Django's allowed hosts and CSRF trusted origins automatically.

To create the production admin account after deploying, open the Render Shell
and run `python manage.py createsuperuser`. The local-only
`create_class_admin` command is disabled when `DEBUG=False`.
