#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

# Pre-create tables & seed when database is available at build time (SQLite / external DB).
# On Blueprint initial deploys where managed DB initializes after build, startCommand runs seed-data safely.
flask --app wsgi seed-data || echo "Build-time seed skipped; startCommand will initialize database on boot."
