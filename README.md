# AGS-PROJ01 — JK Traders

Web clone of the **JK Traders** (துரை மாட்டுத்தீவனம் / Durai Maattu Theevanam)
cow-feed business app, rebuilt as a Django + SQLite web application that mirrors
the original mobile app's screens, navigation, and look — intended to be wrapped
as an APK and self-hosted.

## Stack
- **Django 5.2** (project `jk`, app `core`)
- **SQLite** (`jk.sqlite3` — git-ignored; real business data stays local)
- WhiteNoise for static files; PWA manifest + icons

## Local setup
```bash
python -m venv venv
venv/Scripts/activate        # Windows (use source venv/bin/activate on *nix)
pip install django whitenoise
python manage.py migrate
python manage.py import_data  # seeds from data/old_data.json (local, not in repo)
python manage.py runserver
```

## Notes
- Copy `.env.example` to `.env` and fill in your own values. `.env` is git-ignored.
- Real business data (`jk.sqlite3`, `data/`) is intentionally **not** committed to
  this public repo. Seed it locally or on the deploy host.
