# DOCO

A home for the family's paperwork. Scan it with your phone, find it in seconds, and keep it safe on your own server.

![Home screen with upcoming expiry dates and recent documents](docs/screenshots/home.jpg)

<p>
  <img src="docs/screenshots/scan-edges.jpg" width="270" alt="Scanning: page corners found on a photo">
  <img src="docs/screenshots/scan-result.jpg" width="270" alt="Scanning: the flattened, cleaned page">
</p>

## What it does

- **Scan** with the phone camera. Page edges are found for you, and you can drag the corners if not.
- **Search** every word, including inside photos and scanned PDFs (text recognition runs on your server).
- **Sorts itself** by type, sender and date, and shows what is about to expire.
- **Family accounts.** Browse each other's documents person by person, or keep a document or folder private.
- **Ask questions** like "when does my passport expire?" using OmniBridge, OpenAI, Anthropic, Gemini or Ollama.
- **Backups** to two more disks and to Google Drive, as ordinary folders of PDFs.
- **Installs like an app** on iPhone, Android and desktop.

## Running it

You need Docker.

```bash
cp .env.example .env    # pick your folders and, optionally, an AI provider
./scripts/deploy.sh --init   # first time only; later just ./scripts/deploy.sh
```

Open `http://your-server:8095` and create the first account. That one is the admin.

Each folder gets a `.doco-volume` file. If a disk isn't mounted the file is missing: DOCO skips that backup, and refuses to start at all if it is the library, rather than coming up empty.

The `.env` file holds your API key, so it is ignored by git.

### A secure address

Phones only offer "Install app" over https. With [Tailscale](https://tailscale.com) that is one command, and nothing is exposed to the internet:

```bash
sudo tailscale serve --bg --https=8444 http://127.0.0.1:8095
```

Set `DOCO_PUBLIC_URL` to that address. Family members install Tailscale on their phones, join your network, and open it.

### Google Drive

In DOCO, go to **Settings, Storage and backup** and follow the steps there. You create your own Google credentials once, and DOCO asks only for the `drive.file` permission, so it can see nothing but what it uploaded.

## Your backups

Each backup folder looks like this:

```
DOCO/
  Sam/2026/Bills/2026-11-04 Electricity [12].pdf
  Sam/2026/Bills/2026-11-04 Electricity [12].json
  Riya/...
  Removed/...        anything that was binned
  _originals/        files exactly as they were added (disks only)
  _database/         database snapshots, daily and after new copies
```

You can browse it without DOCO. To rebuild a whole server from one disk:

```bash
python3 scripts/restore.py /mnt/disk2/DOCO /home/you/doco/library
```

Disk backups include the key that protects your saved API keys, and nothing in them is encrypted. Treat those drives like a filing cabinet.

## Developing

```bash
cd backend && uv sync && uv run pytest
uv run uvicorn doco.main:app --reload      # API on :8000

cd frontend && npm install && npm run dev  # web app, proxying the API
```

Built with FastAPI, SQLite, OCRmyPDF, OpenCV, React and TypeScript. The reasoning behind the choices is in [docs/design.md](docs/design.md).

## Licence

MIT
