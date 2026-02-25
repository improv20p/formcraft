# FormCraft10 (Django)

**What’s in this build**
- ✅ New Form → **Save returns to Admin list**.
- ✅ **Edit Form → Save returns to Admin list**.
- ✅ **Robust slug** generation: normalized, uniqueness enforced with numeric suffix, and IntegrityError-safe retry.
- ✅ Unpublished forms show a **Publish guidance** page instead of the live form.
- ✅ **Admin list UX**: unpublished rows greyed out, public link disabled, and a **Copy link** button next to each slug.
- ✅ All links avoid 404s (catch‑all fallback → "Under Development").
- ✅ Pre‑generated migration with default superuser `superuser1 / 123`.

## Start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```
