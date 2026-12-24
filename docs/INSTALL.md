# Install

## Docker
`docker compose up -d --build`, then open http://localhost:8000. Data is kept in the `data` volume. The port is bound to this computer only. To use it from other machines, put an HTTPS reverse proxy in front, add the host name to `AGENTHUB_ALLOWED_HOSTS` and set `AGENTHUB_COOKIE_SECURE=true`.

## Local setup
```bash
cd frontend && npm ci && npm run build
cd ../backend
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```
Run a single process (no `--workers`). The database is created and migrated on start.

For interface development, run `npm run dev` in `frontend/` while the backend runs on port 8000.

## Settings
All are environment variables; see [.env.example](../.env.example). Without Docker, set them in your shell.

## Backup
Stop the server and copy the data folder (`backend/data`, or the Docker volume). "Download backup" on the Memory screen exports your content as JSON.
