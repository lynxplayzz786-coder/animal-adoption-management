# PawsHome — Animal Adoption Management System

A full-stack Flask web application designed to modernize shelter animal discovery, chronological veterinary vaccination tracking, home-suitability screening, scheduled shelter visits, and atomic adoption finalization (`Group BCA_2`, Gulzar Group of Institutes, Khanna · IKG PTU Jalandhar).

## Key Features
- **Public Discovery & Search (`public_bp`):** Browse all rescued companions without forced signup, filter across 7 dimensions (keyword, species, gender, age group, size, vaccination status, adoption status) with query-preserving pagination, and inspect chronological `VaccinationRecord` tables.
- **Adopter Portal (`adopter_bp`):** Bookmark favorites, submit structured home-suitability applications, track 4-stage application progress (`Submitted -> Reviewed -> Visit Scheduled -> Adopted`), view assigned shelter slots or rejection feedback, and withdraw pending requests.
- **Shelter Admin / Staff Console (`admin_bp`):** Manage pet CRUD (`PH-nnn`), log immunizations, review applications with atomic double-adoption locking (auto-rejecting rival requests on completion), toggle user activation, monitor 3 interactive Chart.js visualizations, and download formula-safe CSV exports.
- **Production & Offline Ready:** Vendored Bootstrap `5.3.3`, Bootstrap Icons `1.11.3`, Chart.js `4.4.4`, and offline-generated Pillow pet portraits (`720x540`). Supports Render PostgreSQL, MySQL (`PyMySQL`), and zero-config local SQLite fallback.

## Quick Local Setup

### 1-Click Auto Setup (Recommended for Sharing via ZIP)
1. Extract the ZIP folder on the target PC (requires **Python 3.11+** installed).
2. **Windows:** Double-click **`setup_and_run.bat`**
   **macOS / Linux:** Run `bash setup_and_run.sh`
   *(Automatically creates `.venv`, installs dependencies on first run, seeds `instance/pawshome.db`, starts Flask, and opens `http://127.0.0.1:5000` in your browser.)*

### Manual Setup
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
flask --app wsgi seed-data
flask --app wsgi run
```

Run automated tests:
```bash
pytest -v -W error
```

## Render Deployment

See [`RENDER_DEPLOYMENT.md`](RENDER_DEPLOYMENT.md) for complete Blueprint (`render.yaml`) and manual Render Web Service setup steps, including persistent PostgreSQL configuration and seeded accounts.
