# Agent Scout — Telegram Callback Worker

A zero-dependency Cloudflare Worker (free tier) that makes the buttons on Agent Scout's
Telegram PR alerts work:

| Button | Callback data | What the worker does |
| --- | --- | --- |
| ✅ Merge PR #N (low risk only) | `scout_merge:N` | Re-checks the PR is open and **not** labeled `risk:medium` / `risk:high` (or titled `[medium risk]` / `[high risk]`), then squash-merges it |
| 🔍 View Diff | URL button | Opens the PR (handled by Telegram, not the worker) |
| 🗑️ Close #N | `scout_close:N` | Closes the PR and offers 4 reason buttons |
| Duplicate / Too niche / Low quality / Unsafe | `scout_label:N:<reason>` | Adds `reject:<reason>`, which the weekly `reflect` run learns from |

Every request must carry Telegram's webhook secret header, and only your Telegram user ID
can act. Everything else gets `401` (bad secret) or an "Unauthorized" toast.

## Setup (5 steps)

### 1. Create the bot (BotFather) and find your user ID
1. In Telegram, message **@BotFather** → `/newbot` → follow the prompts. Copy the **bot token**.
2. Message **@userinfobot** (or any "my ID" bot) and copy your numeric **user ID**.
3. Send your new bot any message (e.g. `/start`) so it can message you back.

### 2. Create a fine-grained GitHub PAT
GitHub → **Settings → Developer settings → Personal access tokens → Fine-grained tokens →
Generate new token**:
- **Repository access:** *Only select repositories* → your `agent-scout` repo only.
- **Repository permissions:**
  - **Pull requests: Read & write** (read, merge, close, label PRs)
  - **Contents: Read & write** (required by the merge endpoint)
- Pick a short expiry and copy the token.

### 3. Deploy the worker and set its secrets
From PowerShell (needs Node.js; `npx` fetches Wrangler on first use):

```powershell
cd telegram-worker
npx wrangler login
npx wrangler deploy
npx wrangler secret put TELEGRAM_BOT_TOKEN       # bot token from step 1
npx wrangler secret put TELEGRAM_WEBHOOK_SECRET  # any long random string (A-Z a-z 0-9 _ -)
npx wrangler secret put ALLOWED_USER_ID          # your numeric Telegram user ID from step 1
npx wrangler secret put GITHUB_TOKEN             # fine-grained PAT from step 2
npx wrangler secret put GITHUB_REPO              # e.g. your-username/agent-scout
```

To generate a webhook secret in PowerShell:

```powershell
-join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
```

`wrangler deploy` prints your worker URL, e.g. `https://agent-scout-telegram-bot.<subdomain>.workers.dev`.

### 4. Point Telegram's webhook at the worker
Replace the three placeholder values, then run in PowerShell:

```powershell
$BotToken = "<TELEGRAM_BOT_TOKEN>"
$WorkerUrl = "https://agent-scout-telegram-bot.<subdomain>.workers.dev"
$WebhookSecret = "<TELEGRAM_WEBHOOK_SECRET>"
Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$BotToken/setWebhook" `
    -ContentType "application/json" `
    -Body (@{ url = $WorkerUrl; secret_token = $WebhookSecret; allowed_updates = @("callback_query"); drop_pending_updates = $true } | ConvertTo-Json)
```

It should return `ok: True`. Check it any time with
`Invoke-RestMethod "https://api.telegram.org/bot$BotToken/getWebhookInfo"`.

### 5. Let the Scout send alerts
In the `agent-scout` GitHub repo → **Settings → Secrets and variables → Actions**, add
`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (your user ID from step 1, or a group chat ID).
Optionally add `TELEGRAM_SKILL_TOPIC_ID` for a forum topic. The next proposal PR will arrive
with working buttons.

## Notes
- Secrets live only in Cloudflare (`wrangler secret put`); `wrangler.toml` holds none.
- Scout labels each proposal PR `risk:<level>`. The worker refuses 1-tap merges of
  `risk:medium` / `risk:high` PRs even if a merge button somehow reaches them.
- Branch protection rules that require reviews or checks will make merges fail. The worker
  then shows GitHub's error as an alert, and nothing else changes.
- Run the worker's offline tests with `node --test telegram-worker/test/worker.test.mjs` (Node 18+).
