# FormCraft10 – Notes

- New Form → Save returns to Admin list (not Edit page).
- Edit Form → Save returns to Admin list (fixed).
- Slug handling is normalized & collision-proof (auto suffixes), with race-safe retry.
- Unpublished forms do not render the form UI; a guidance page appears.
- **Admin list tweaks**: unpublished rows are greyed out and their public link is disabled; a **Copy link** button appears next to the slug.
- All links resolve: unknown paths fall back to an "Under Development" page.
- Default superuser is created on first migration: `superuser1 / 123` (email: `superuser1@formcraft.com`).
- Pre‑generated migrations included; you can run only `migrate`.

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```
Login with `superuser1 / 123` at `/login`.
