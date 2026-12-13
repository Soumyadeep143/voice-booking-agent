# Studio Desk: Voice Booking Agent

Studio Desk is a local browser demo for booking a 30-minute studio visit. The caller chooses a slot, hears the agent read it back, and explicitly confirms. The app shows each turn in a live transcript and saves a booking reference and call record to SQLite. The same state machine works with speech, typed replies, or slot buttons.

```text
browser microphone ---> browser speech recognition ---+
                   \--> MediaRecorder -> Whisper -----+--> FastAPI /turns
browser text / slot button ----------------------------+         |
                                                                 v
                        +--- live transcript <--------- state machine
agent reply ------------+                                       |
                        +--- browser text-to-speech             v
                                              SQLite: slots, bookings, calls
```

## Run locally

Use Python 3.10+ (tested on 3.10). Run these commands from the repo root:

```sh
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn booking_agent.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Click **Start call**, choose a listed option, then say or type `yes`. A confirmed slot disappears from the inventory for subsequent calls. Click **Download call JSON** to export the booking and timestamped transcript. On machines with no system timezone data, install `tzdata` into the virtual environment.

### Voice options (no paid services or keys)

- **Browser speech:** In a browser that exposes `SpeechRecognition` (for example desktop Chrome where speech recognition is available), allow microphone access, click **Use mic**, and speak one turn. The browser can send your mic audio to its speech service, so internet access and browser/vendor support may be required.
- **Local Whisper:** If browser recognition is unavailable or you prefer to keep mic audio on your machine, install the optional dependencies and start the server as shown below. Pick **Local Whisper** in Audio settings. Click **Use mic**, speak, then click **Stop & transcribe** (or wait eight seconds). Each recording is sent to the local server, processed on CPU, and not stored. The first use downloads the public `tiny.en` model without a key; later runs can use the cached model offline. Allow a few seconds on the first turn. Record on localhost so the browser will permit mic access.
- **Spoken replies:** Keep **Speak agent replies** checked for browser text-to-speech. This needs a voice available on your device; if playback is unavailable, read the transcript.
- **Keyboard fallback:** No mic, key, model or speech service needed. Type `option two`, then `yes` (or click an open slot and type `yes`). Use **Simulate silence** twice to see the no-response flow. This is the same backend path as voice, not a separate mock. To run the entire happy path from a second terminal: `python scripts/text_demo.py`.

```sh
python -m pip install -r requirements-voice.txt
ENABLE_LOCAL_WHISPER=1 python -m uvicorn booking_agent.app:app --host 127.0.0.1 --port 8000
# PowerShell: set $env:ENABLE_LOCAL_WHISPER = "1" before the uvicorn command.
# Optional offline warmup while online: python -c "from faster_whisper.utils import download_model; download_model('tiny.en')"
```

## Booking rules

```text
choose_slot -- available option --> confirm_slot(selected slot)
confirm_slot -- different option -> confirm_slot(new slot)
confirm_slot -- no/change -------> choose_slot
confirm_slot -- yes, slot free --> booked (terminal)
confirm_slot -- yes, slot gone --> choose_slot (no booking)
either active state -- cancel or two consecutive silent turns --> ended (terminal)
```

A first silent turn prompts the caller again. Choosing a slot does not hold it. On `yes`, a SQLite write transaction checks availability, writes the unique reservation, and saves the turn together. If two callers confirm the same slot, only one succeeds. A revision field prevents a repeated or stale turn from being applied twice.

## Real vs. simulated

**Real:** Microphone capture on supported browsers, optional on-device Whisper transcription via the local server, browser speech playback when a voice is installed, a turn-by-turn transcript, and database-backed reservations and call records. A confirmed reservation actually removes that slot from this app's local inventory. The API is documented at [localhost:8000/docs](http://127.0.0.1:8000/docs).

**Simulated:** Studio Desk is a fictional business. Six demo slots are seeded over the three days after the database is first created (IST). There is no external studio calendar, phone number, email, payment, or real-world reservation. **Simulate silence** injects the same event that a no-speech result sends. Voice is push-to-talk, not a phone call or continuous transcription.

**Data and reset:** The default database is `data/studio-desk.sqlite3`. To replay on fresh slots without changing older records, launch with a new `BOOKING_DB`, for example `BOOKING_DB=data/recording.sqlite3 python -m uvicorn booking_agent.app:app`. A call record is accessible by its call ID, with no login. Bind to localhost, avoid entering sensitive data, and do not deploy this demo as-is. Browser speech may use an online vendor; keyboard input and a cached local model need no external audio service.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests cover a confirmed booking, a competing caller taking the slot, changing the choice, repeated silence, ambiguous confirmations, stale submissions, API validation, and records surviving a restart. `booking_agent/flow.py` is the pure state machine; `store.py` owns transactions and records; `app.py` exposes the API and serves `static/`.

The [60-second recording script](DEMO.md) includes a keyboard-only backup.
