# Deploying PawsHome to Render

This project is pre-configured for **Render** via [`render.yaml`](render.yaml), [`build.sh`](build.sh), [`Procfile`](Procfile), [`.python-version`](.python-version), and [`wsgi.py`](wsgi.py).

---

## Option A — One-Click Blueprint Deploy (`render.yaml`)

1. Push this project folder to a **GitHub** (or GitLab) repository:
   ```bash
   git init
   git add .
   git commit -m "Prepare PawsHome for Render deployment"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
   *(The included `.gitignore` automatically keeps `.venv/`, `.env`, `instance/`, and temporary Office lock files out of Git.)*
2. In the **Render Dashboard**, click **New + -> Blueprint**.
3. Select your repository and click **Apply**.
   - Render reads `render.yaml`, installs dependencies on **Python `3.12.8`**, auto-generates a strong 32+ character `SECRET_KEY`, runs `flask --app wsgi seed-data && exec gunicorn wsgi:app ...`, and checks `/health`.

---

## Option B — Manual Render Web Service Setup

1. In Render Dashboard, click **New + -> Web Service** and connect your GitHub repository.
2. Configure these exact service fields:
   - **Language / Runtime:** `Python 3`
   - **Build Command:** `bash build.sh`
   - **Start Command:** `flask --app wsgi seed-data && exec gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
   - **Health Check Path:** `/health`
3. Under **Environment Variables**, set:
   - `FLASK_APP` = `wsgi.py`
   - `FLASK_ENV` = `production`
   - `SHOW_DEMO_LOGIN` = `True`
   - `SECRET_KEY` = *(click **Generate** or paste any 32+ character random string)*
   - `PYTHON_VERSION` = `3.12.8`
   - `DATABASE_URL` =
     - Leave empty for an instant demo backed by SQLite (automatically re-seeded on boot), **or**
     - Paste a **Render PostgreSQL** Internal Database URL (`postgres://...` / `postgresql://...`), **or**
     - Paste a cloud **MySQL** URI (`mysql+pymysql://user:pass@host:3306/dbname`).

---

## Database & Storage Notes

- **Persistent Storage (Recommended for Real Data):** On Render's Free Web Service plan, local filesystem edits reset when the container restarts. Attach a **Render PostgreSQL** or external **MySQL** instance via `DATABASE_URL` to persist registrations, animals, vaccinations, and adoptions across restarts.
- **Seeded Demo Login Accounts (Also Available via Quick-Fill Buttons on `/auth/login`):**
  - **Shelter Admin:** `admin@pawshome.org` / `Admin@2026!` *(change immediately on `/auth/profile` after first login)*
  - **Shelter Staff:** `staff@pawshome.org` / `Staff@2026!`
  - **Sample Adopter:** `aarav.mehta@example.com` / `Adopter@2026!`
