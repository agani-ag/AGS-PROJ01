# Project AGS-PROJ01 — JK Traders
## Cow-feed business app (web clone)

Django + SQLite web clone of the **JK Traders** (துரை மாட்டுத்தீவனம் /
Durai Maattu Theevanam) cow-feed mobile app — same screens, drawer navigation
and look — built to be self-hosted and wrapped as an APK. Hand-written CSS
(no CDN) for a fast, lightweight response.

## Local setup
```
python -m venv venv
venv/Scripts/activate
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py runserver
```
Seed the data locally (not in repo): `python manage.py import_data`.

## Deploy / update (git pull → makemigrations → reload)
Migration files are **not** committed — `models.py` is the single source of truth
and each environment builds its own. (The empty `migrations/__init__.py` package
*is* committed, so one bare `makemigrations` bootstraps every app.) To ship an
update on the host (e.g. PythonAnywhere):
```
git pull
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
# then Reload the web app
```
No `collectstatic` needed — WhiteNoise serves static files from source
(`WHITENOISE_USE_FINDERS`). On PythonAnywhere, leave the `/static/` mapping empty
so requests reach the app.

## Notes
- No `.env` is needed — Django runs on built-in defaults. For a public production
  host, set `SECRET_KEY` and `DEBUG=0` as real environment variables.
- Real business data (`jk.sqlite3`, `data/`) is git-ignored and stays local; it is
  never pushed to this public repo. Seed it privately on the deploy host.
