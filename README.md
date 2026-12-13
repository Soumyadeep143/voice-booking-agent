# Studio Desk · Voice Booking Agent

![Tests](https://img.shields.io/badge/local%20tests-14%20passed-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-92.72%25-brightgreen)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/Soumyadeep143/voice-booking-agent/main)](https://github.com/Soumyadeep143/voice-booking-agent/commits/main/)

A browser voice agent that confirms a studio visit, reserves the slot in SQLite, and saves the call transcript. No paid API keys.

![Actual browser session: the caller types option two and yes; the transcript updates and the booked slot disappears](docs/studio-desk-demo.gif)

[View the still screenshot](docs/studio-desk.png).

## What the demo shows

> **Fictional studio.** A confirmation reserves a slot inside the local demo database only. No external calendar or real business is connected.

- **Speak or type.** Choose an open slot, hear or read it back, then confirm. Pick a different slot if you change your mind.
- **See the outcome as it happens.** The transcript updates each turn. The confirmed slot disappears from availability and the call record can be downloaded as JSON.
- **See what happens when things go wrong.** Two callers can't claim the same slot. One silent turn prompts a retry; a second closes the call without booking.

```mermaid
flowchart LR
    mic[Browser microphone] --> stt[Browser speech or local Whisper]
    stt --> api[FastAPI call turn]
    typed[Text or slot button] --> api
    api --> flow[Booking state machine]
    flow --> sql[(SQLite state, transcript and reservations)]
    sql --> reply[Agent reply and current availability]
    reply --> transcript[Live transcript]
    reply --> tts[Browser text-to-speech]
```

## Quickstart

### Python

```sh
git clone https://github.com/Soumyadeep143/voice-booking-agent.git
cd voice-booking-agent
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn booking_agent.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Click **Start call**, type `option two`, then `yes`. Click **Download call JSON** to save the transcript and booking reference. Or run `python scripts/text_demo.py` from a second terminal for the same booking flow over HTTP.

### Deploy locally with Docker Compose

```sh
cp .env.example .env
docker compose up --build --wait --wait-timeout 45
```

The service runs as a non-root user and binds to localhost. The SQLite file is the only application state: it contains reservations, slots, and transcripts. The named volume keeps that file across restarts. If enabled, Whisper can also cache its downloaded model there; that cache is not user data. `/healthz` checks database readiness. `docker compose down` stops the service; use `docker compose down --volumes` only when you want to delete the local call records. Dependencies are pinned at the direct-requirement level.

### Voice without a paid key

| Mode | How to try it | What to expect |
| --- | --- | --- |
| Browser speech | Allow microphone access, click **Use mic**, and say one reply. | Requires a supported browser. The browser may send audio to its speech service. |
| Local Whisper | Install `requirements-voice.txt`, start the server with `ENABLE_LOCAL_WHISPER=1`, and select **Local Whisper** in Audio settings. | Audio is processed by the local server and not saved. The first use downloads the `tiny.en` model; later runs can use the cached model offline. |
| Typed replies | Type `option two`, then `yes`. | No mic, model, key, or speech service. Same backend. |

```sh
python -m pip install -r requirements-voice.txt
ENABLE_LOCAL_WHISPER=1 python -m uvicorn booking_agent.app:app --host 127.0.0.1 --port 8000
```

For PowerShell, set `$env:ENABLE_LOCAL_WHISPER = "1"` before running Uvicorn. For Docker, set `ENABLE_LOCAL_WHISPER=1` in `.env` and rebuild. In local Whisper mode, click **Stop & transcribe** after speaking or wait eight seconds. Leave **Speak agent replies** on for browser playback if your device has a voice installed. Use localhost for mic permissions.

## How the booking flow works

| Current state | Caller input or event | Result |
| --- | --- | --- |
| `choose_slot` | Available option number | Proposes that slot and moves to `confirm_slot`. No hold yet. |
| `confirm_slot` | Different option / `no` | Proposes a different available slot or clears the selection and asks again. |
| `confirm_slot` | `yes` | Checks inventory inside the write transaction. If available, saves the reservation and reference; otherwise returns to `choose_slot`. |
| Either active state | First silent turn | Prompts again without booking. |
| Either active state | Two silent turns in a row / cancel | Ends the call without booking. |

`booking_agent/flow.py` handles transitions without I/O. `store.py` commits the reservation, turn, and call state together; a unique slot constraint and serialized write prevent double booking. Revisions reject stale turn submissions. FastAPI serves the API and browser UI. [Interactive API docs](http://127.0.0.1:8000/docs) are available while the app is running locally.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest --cov --cov-report=term-missing
```

The v1.0.0 run measured **92.72% combined statement and branch coverage** for `booking_agent` (Python backend only; not JavaScript or live-device audio).

- Confirmation and saved call record, including across a restart
- Competing confirmations for one slot, with the losing caller offered a retry
- Changes of mind, including switching to an unavailable option
- Silence, cancellation, and ambiguous input without accidental booking
- Stale turns, input validation, and database readiness

See [verification notes](VERIFICATION.md) for the browser and audio checks and their limits.

## What's real and what's simulated

| Real | Simulated or out of scope |
| --- | --- |
| Push-to-talk microphone capture, transcription options, live transcript and browser speech on supported devices | No phone number, telephony provider, or continuous listening |
| SQLite reservations, call records, and updated local availability | Fictional studio and seeded inventory, no external booking, payments, email or calendar integration |
| The no-speech path for an empty transcription | The **Simulate silence** button sends the same event without needing a microphone |

On the first run, SQLite seeds six slots across the next three days in IST. To start with fresh slots and keep old records, set `BOOKING_DB` to a new path, such as `data/recording.sqlite3`. The demo has no login; keep it on localhost and avoid entering sensitive data. A public deployment would need authentication, rate limits, a data retention policy, and a real inventory integration.

## 60-second demo script

| Time | What to show |
| --- | --- |
| 0–8s | Open Studio Desk, explain the booking goal, and start a call. |
| 8–20s | Say **Option two**, then show the proposed time. |
| 20–34s | Say **Yes, please**, then show the booked status and reference. |
| 34–47s | Show the slot is gone and download the JSON call record. |
| 47–60s | Explain the shared state machine and what the tests cover. Clarify that the studio is fictional. |

Use the [full recording script](DEMO.md) for timing and narration. Test audio before recording or use the keyboard fallback.

## Project links

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## License

Released under the [MIT License](LICENSE).
