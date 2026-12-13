# Verification

- `python -m pytest --cov --cov-report=term-missing`: **14 passed**, with **92.72%** combined statement and branch coverage for the Python backend. Includes concurrent confirmations, a changed selection, two silent turns, and persistence across a server restart.
- Real FastAPI server with Whisper disabled: `scripts/text_demo.py` returned `Saved: booked | 5 turns | SD-B4D51C65CD94` and retrieved the matching record.
- Headless Chrome: typed option 2, changed to option 3, confirmed, and downloaded the real 7-line call JSON (`SD-F85D3B5C0BDD`). A separate call ended without booking after two silence events. Checked desktop and mobile layouts visually.
- No-key local Whisper: Chrome captured synthetic speech from a test audio device through `MediaRecorder`. Local Whisper transcribed it as `Option 1, please.` and the state changed to awaiting confirmation. A typed `yes` completed booking `SD-48C2FFC7FAE4`. Separately, the real local transcription endpoint returned `Yes, please.` from a second synthetic fixture.
- Not verified here: a physical microphone, the browser vendor's recognition service, or audible browser speech playback. Headless Chrome exposed the speech synthesis API but reported zero installed voices. Before recording the voice demo, check your own mic and playback, or use the keyboard fallback.

These were disposable demo databases. Nothing was sent to a real studio or committed to an external calendar.
