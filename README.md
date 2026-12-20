# Finance Web

A modular Flask dashboard hosted on the UGREEN NAS and connected to an existing PostgreSQL database.

## Current milestone

- Flask application factory
- PostgreSQL connection pool using psycopg 3
- Read-only database health check at `/health`
- Configurable grouped navigation and dashboard tiles
- Placeholder pages for Accounts, Transactions, and Reports
- Docker deployment

No database tables are created or modified by this starter application.

## Configure

1. Copy `.env.example` to `.env`.
2. Set `DB_USER` and `DB_PASSWORD`.
3. Set a unique, long `FLASK_SECRET_KEY`.
4. Confirm the NAS PostgreSQL service accepts connections from Docker containers.

Do not commit `.env` to Git.

## Run with Docker

From the project directory:

```bash
docker compose up --build -d
```

Open:

- Dashboard: `http://NAS_IP:5000`
- Database health: `http://NAS_IP:5000/health`

Stop:

```bash
docker compose down
```

## Run locally for development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

## Add or disable navigation items

Edit `app/core/navigation.py`. Each item has an `enabled` property. Setting it to `False` hides it from the dashboard and dropdown. It does not delete its code or database data.

## Security notes

- Keep the application on your trusted LAN initially.
- Do not expose port 5000 directly to the public internet.
- Use a dedicated PostgreSQL application role with only the required permissions when practical.
- The initial health check executes only `SELECT 1`; it does not write to the database.
- The default Flask secret key is for development only. Set `FLASK_SECRET_KEY` in `.env`.
