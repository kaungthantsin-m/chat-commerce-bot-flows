# Chat commerce bot flows: Messenger + Telegram (cleaned demo)

The deterministic half of a production sales bot for a streaming subscription in Myanmar. Customers buy, renew and
sign their TV in from a Messenger or Telegram chat, with buttons and step-by-step prompts in Burmese and English. Each
paid order becomes a card in a staff Telegram group, and one tap creates or extends the account and sends the
customer their sign-in details.

The AI half (the Claude + Gemini support agent that answers free-form questions) is a separate repo. In production it
takes the router's last branch, "anything else".

> This is a cleaned, runnable extract of a production bot, made for a portfolio. The brand, real prices, customer
> data, tokens and server addresses are removed. The media server is a fake with the same API shapes as a
> Jellyfin-compatible server, and every number is made up. It is condensed from about 10,000 lines. Left out: payment
> by QR (it lives in the AI agent repo), receipt reading, the free trial, Netflix/Spotify resale and the admin portal.

```mermaid
flowchart LR
  FB[Messenger webhook\nHMAC verified] --> R
  TG[Telegram webhook\nsecret token] --> R
  R{router} -->|1 duplicate| X[dropped]
  R -->|2 button / chip| H[handler by payload]
  R -->|3 open flow| S[current step]
  R -->|4 6-digit code| QC[Quick Connect]
  R -->|5 rules| F[buy / renew / check]
  R -->|6 else| M[menu or AI agent]
  S --> B[buy: device → plan → duration →\nreceipt → username → password → confirm]
  B --> C[staff card in Telegram]
  C -->|approve / re-tier / reject / void / undo| A[create or extend account]
  A --> MS[(media server)]
  A --> CU[credentials to customer]
```

## What it shows

| Area | Where | What |
|---|---|---|
| Router | `bot/router.py` | One entry for both channels; seven dispatch rules in a fixed order; a step that doesn't understand its input falls through, so typing "renew" mid-buy switches flows (credential steps excepted) |
| Conversation state | `bot/state.py` | One flow row per chat (flow, step, JSON data) in SQLite; webhook redeliveries dropped by `INSERT OR IGNORE` on the message id |
| Buy flow | `bot/flows/buy.py` | Seven validated steps, step back, cancel; "username / password" in one message; a spaced name offered joined; "Password.123" never taken as a username; confirm never submits a cheaper term than the customer's last explicit pick |
| Staff approval | `bot/flows/approval.py` | Telegram inline keyboards edited in place; only the staff chat is obeyed; each tap claimed once by a unique key before any work; the card moves pending → processing by compare-and-set; approve at the duration the money buys; reject with a reason; void without telling the customer; undo a reject for 10 minutes |
| Renew / check | `bot/flows/renew.py` | A chat sees only its own accounts; several accounts means a picker, never a guess; renewal extends from the later of the end date and now |
| Quick Connect | `bot/flows/quick_connect.py` | The TV's 6-digit code read from a sentence (narrow on purpose: no payment ids or phone numbers), the account named in the same message or picked with the code carried along, expired / device-limit answers |
| Intent rules | `bot/intent.py` | Burmese and English patterns first; a negation beats the verb it contains; a bare "ယူမယ်" means buy for a new chat and renew for an existing customer |
| Webhooks | `bot/webhooks.py` | HMAC-SHA256 for Messenger and the secret token for Telegram, both failing closed; quick 200s with work in the background |

## Stack

Python 3.11+, Flask, requests, SQLite, pytest. Messenger Send API and Telegram Bot API through plain HTTP.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python demo.py            # offline: buy → staff approval → TV sign-in → renewal
flask --app bot.webhooks run --port 8000   # webhooks, mock mode unless tokens are set (.env.example)
```

## Tests

```bash
pytest                    # 26 tests, offline
```

They cover the full purchase, re-asking at every step, username rules, cancel and step back, the duration guard,
switching flows mid-buy, redelivered webhooks, staff-chat-only approval, double taps, re-tiering, reject and undo,
voiding, a server-side name clash, renewal date maths, account isolation, Quick Connect parsing and routing, the
intent rules, Telegram updates and webhook signatures.
