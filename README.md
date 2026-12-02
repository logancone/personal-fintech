# personal-fintech

A personal finance dashboard. The FastAPI backend syncs bank transactions from Plaid into SQLite every 6 hours (and on demand), and a React frontend shows cash flow, categories and merchants.

## Development (Windows)
```powershell
C:\Users\logan\anaconda3\python.exe -m venv .venv     # once
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn backend:app --reload   # API on :8000
```
In another terminal: `cd frontend_test; npm install; npm run dev`.

### Configuration (`.env`, never committed)
| Variable | Purpose |
| --- | --- |
| `PLAID_ENV` | `sandbox` or `production` |
| `PLAID_CLIENT_ID` | Plaid client id |
| `PLAID_SANDBOX_SECRET` | Plaid sandbox secret |
| `PLAID_PRODUCTION_SECRET` | Plaid production secret |
| `PLAID_REDIRECT_URI` | Optional, for OAuth institutions |
| `DATABASE_URL` | Optional, default `sqlite:///app_database.db` |
| `SYNC_INTERVAL_MINUTES` | Optional, default `360` (6 hours) |

## Deploying to the laptop (Linux + Docker)
```bash
git clone <your repo url> personal-fintech && cd personal-fintech
cp .env.example .env && nano .env      # fill in real Plaid values
chmod 600 .env
docker compose up -d --build
```
The app is then at `http://127.0.0.1:8000` on the laptop. The database lives in `./data/app_database.db`; after the first start, run `chmod 600 data/app_database.db`.

If you already linked your bank on the dev machine, copy that `app_database.db` into `data/` (over SSH/USB, never via git) to keep the same Plaid connection instead of re-linking.

Update to the latest code:
```bash
git pull && docker compose up -d --build
```

Backups: `scripts/backup.sh` snapshots the DB into `data/backups/` and keeps 14 copies. Install `sqlite3` and add the cron line from the top of the script with `crontab -e`.

### Laptop checklist
- [ ] Firewall: `sudo ufw default deny incoming && sudo ufw allow OpenSSH && sudo ufw enable` (SSH only).
- [ ] Remote access via **Tailscale** (recommended) or a Caddy/nginx reverse proxy **with authentication**. Never forward port 8000. Because the port is bound to localhost, use `sudo tailscale serve --bg 8000` so devices on your tailnet can reach it at the laptop's Tailscale HTTPS address.
- [ ] Keep running with the lid closed: set `HandleLidSwitch=ignore` (and `HandleLidSwitchExternalPower=ignore`) in `/etc/systemd/logind.conf`, then `sudo systemctl restart systemd-logind`. Disable suspend in power settings.
- [ ] Security updates: `sudo apt install unattended-upgrades && sudo dpkg-reconfigure unattended-upgrades`.
- [ ] Permissions: `chmod 600 .env data/app_database.db`.
- [ ] Docker starts on boot: `sudo systemctl enable docker` (compose uses `restart: unless-stopped`).

## Security notes
- **The API has no authentication**, and the database stores the Plaid access token in plaintext. Anyone who can reach port 8000 can read all your transactions.
- Compose binds the port to `127.0.0.1` only. Reach it through Tailscale or an authenticated reverse proxy; never expose it to the internet or your whole LAN unprotected.
- Before enabling any remote access, consider adding auth (e.g. basic auth at the reverse proxy, or a shared-secret header checked by the API). This is not implemented yet.
