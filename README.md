# IRCTC Train PNR Notifier

An automated IRCTC Train PNR status checker and daily alert bot built with the Telegram Bot API, Cloudflare Workers, GitHub Actions, and a Secret GitHub Gist.

## Why I Built This

Recently, I have been traveling frequently between Bengaluru and my hometown. A lot of my train tickets ended up on the Waiting List (WL), and checking the PNR status manually every day to see how the seats were moving—so I could plan alternate transportation if needed—became tedious.

I decided to use my software skills to automate this and treat it as a hands-on project for working with third-party APIs:
- **Initial Plan (WhatsApp via Meta & Twilio):** I originally wanted to send alerts on WhatsApp. However, Meta's WhatsApp Business Cloud API required business verification documents that are hard to obtain as an individual developer. I then tried Twilio, where the trial tier had message limits and restricted custom message payloads.
- **Pivot to Telegram (Shipping the MVP):** Rather than getting blocked on messaging provider hurdles, I pivoted to the Telegram Bot API so I could complete a working Minimum Viable Product (MVP) quickly and reliably.

## Features

- **Instant PNR Lookup:** Send `/pnr <10-digit PNR>` to the Telegram bot for live train, route, coach, seat/berth, and chart status.
- **Automated Daily Alerts:** Send `/track <10-digit PNR>` to receive daily updates at 9:00 AM IST until all passengers are confirmed (`CNF`) or the Date of Journey (`DOJ`) passes.
- **Zero-Cost Serverless Stack:** Uses Cloudflare Workers (free tier, no sleep/cold-start delays), GitHub Actions (free on public repositories), and a Secret GitHub Gist for private state storage.
- **Privacy-First:** User `{ chat_id, pnr, doj }` data is stored only in a Secret GitHub Gist, and GitHub Actions logs only print aggregate counts.

## Architecture

```mermaid
flowchart LR
    U["Telegram User"] -->|"/pnr, /track, /stop"| TG["Telegram Bot API"]
    TG -->|"Webhook POST (instant)"| CF["Cloudflare Worker - worker/worker.js"]
    CF -->|"Fetch PNR status"| IRCTC["api.irctc.dev"]
    CF -->|"Reply to user"| TG
    CF <-->|"Read / Write trackers"| GIST["Secret GitHub Gist - pnr_tracker_state.json"]
    GH["GitHub Actions Cron - Daily 9:00 AM IST"] -->|"src/script.py"| GIST
    GH -->|"Check active PNRs"| IRCTC
    GH -->|"Send daily alerts"| TG
```

### How It Works

1. **Real-Time Layer — Cloudflare Worker (`worker/worker.js`):**
   - Receives instant Telegram webhook `POST` requests (verified via `X-Telegram-Bot-Api-Secret-Token`).
   - Queries `api.irctc.dev` and replies immediately in Telegram.
   - Adds or removes `{ chat_id, pnr, doj }` entries in `pnr_tracker_state.json` inside the Secret Gist for `/track` and `/stop`.

2. **Scheduled Layer — GitHub Actions (`CI.yml` + `src/script.py`):**
   - Runs daily at 9:00 AM IST (`30 3 * * *` UTC) with `BOT_MODE: webhook`.
   - Reads active trackers from the Secret Gist, fetches updated PNR status, and sends daily Telegram alerts.
   - Automatically removes a tracker once all passengers reach `CNF` or `today > DOJ` (and deduplicates `(chat_id, pnr)` pairs).

## Project Structure

```text
.
├── .github/workflows/CI.yml   # Daily 9:00 AM IST cron + manual workflow_dispatch
├── worker/
│   └── worker.js              # Cloudflare Worker handling Telegram webhooks
└── src/
    ├── script.py              # Entry point & daily notification orchestrator
    ├── pnr_service.py         # IRCTC API client, date parser & message formatter
    ├── telegram_service.py    # Telegram Bot API client & polling command handler
    └── gist_store.py          # Secret GitHub Gist read/write persistence
```

## Limitations

- **IRCTC API Free Tier:** PNR data is fetched from [irctc.dev](https://irctc.dev), where the free plan is limited to 10,000 requests. Idle GitHub Actions runs do not consume credits—requests are only made on `/pnr`, `/track`, and daily active tracker checks.
- **Daily Schedule Timing:** GitHub Actions `cron` (`30 3 * * *` UTC / 9:00 AM IST) runs on shared runners and may experience a few minutes of queue delay during peak UTC hours.

## Bot Commands

| Command | Description |
| :--- | :--- |
| `/start` or `/help` | Show available commands |
| `/pnr <10-digit PNR>` | Check PNR status once immediately |
| `/track <10-digit PNR>` | Check now and enable daily 9:00 AM IST alerts until `CNF` or `DOJ` |
| `/stop <10-digit PNR>` | Stop daily alerts for that PNR |

## Setup & Deployment

### 1. Get an IRCTC API Key
1. Sign in to [irctc.dev/dashboard](https://irctc.dev/dashboard) and generate/copy your API key (`IRCTC_DEV_AUTH_TOKEN`).

### 2. Create a Telegram Bot
1. Message `@BotFather` on Telegram and run `/newbot` to get your `TELEGRAM_BOT_TOKEN`.

### 3. Create a Secret GitHub Gist (Private State Store)
1. Go to [gist.github.com](https://gist.github.com) and create a Secret gist with a file named `pnr_tracker_state.json` containing `{}`.
2. Copy the Gist ID from the URL (`GIST_ID`) and create a GitHub Personal Access Token with `gist` scope (`GIST_TOKEN`).

### 4. Configure GitHub Actions Secrets
In your repository **Settings -> Secrets and variables -> Actions**, add:
- `IRCTC_DEV_AUTH_TOKEN`
- `TELEGRAM_BOT_TOKEN`
- `GIST_ID`
- `GIST_TOKEN`

### 5. Deploy the Cloudflare Worker & Set Webhook
1. Create a Worker in [Cloudflare Dashboard](https://dash.cloudflare.com) (or connect this GitHub repo with `npx wrangler deploy worker/worker.js --name train-pnr-notifier --compatibility-date 2024-12-01`).
2. Under **Worker -> Settings -> Variables and Secrets**, add the same 4 secrets from Step 4 (plus an optional `TELEGRAM_WEBHOOK_SECRET` using only letters, numbers, `_`, or `-`).
3. Under **Worker -> Settings -> Triggers -> Cron Triggers**, add `30 3 * * *` (9:00 AM IST daily) so Cloudflare runs the daily check reliably on time.
4. Register the Telegram webhook:
   ```text
   https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook?url=https://<YOUR_WORKER>.workers.dev&secret_token=<TELEGRAM_WEBHOOK_SECRET>
   ```
