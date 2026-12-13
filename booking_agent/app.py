import logging
import os
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Protocol, cast
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from .flow import Event
from .schema import CallRecord, Channel
from .store import CallClosed, OutdatedTurn, Store

STATIC_DIR = Path(__file__).with_name("static")
MAX_AUDIO_BYTES = 2 * 1024 * 1024
ACCEPTED_AUDIO = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav", "application/ogg"}
VOICE_LOCK = Lock()


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0)
    event: Event = "utterance"
    text: str = Field(default="", max_length=300)
    channel: Channel = "text"

    @model_validator(mode="after")
    def validate_event(self) -> "Turn":
        if bool(self.text) != (self.event == "utterance"):
            raise ValueError("An utterance needs text; a silence event must not contain text")
        return self


class WhisperSegment(Protocol):
    @property
    def text(self) -> str: ...


class Transcriber(Protocol):
    def transcribe(
        self, audio: BytesIO, *, language: str, vad_filter: bool, beam_size: int
    ) -> tuple[Iterable[WhisperSegment], object]: ...


@lru_cache(maxsize=1)
def whisper_model() -> Transcriber:
    from faster_whisper import WhisperModel

    return cast(Transcriber, WhisperModel(os.getenv("WHISPER_MODEL", "tiny.en"), device="cpu", compute_type="int8"))


def transcribe_audio(data: bytes) -> str:
    with VOICE_LOCK:
        segments, _ = whisper_model().transcribe(BytesIO(data), language="en", vad_filter=True, beam_size=1)
        return " ".join(segment.text.strip() for segment in segments).strip()[:300]


def create_app(db_path: Path | None = None) -> FastAPI:
    store = Store(db_path or Path(os.getenv("BOOKING_DB", "data/studio-desk.sqlite3")))

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        store.initialize()
        yield

    app = FastAPI(title="Studio Desk Voice Booking", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz", include_in_schema=False)
    def health() -> dict[str, str]:
        if not store.ready():
            raise HTTPException(503, "Booking database unavailable")
        return {"status": "ok"}

    @app.get("/api/config")
    def config() -> dict[str, bool]:
        return {"local_whisper": os.getenv("ENABLE_LOCAL_WHISPER") == "1"}

    @app.post("/api/calls", status_code=201)
    def create_call() -> CallRecord:
        return store.create_call()

    @app.get("/api/calls/{call_id}")
    def get_call(call_id: UUID) -> CallRecord:
        try:
            return store.get_call(call_id.hex)
        except KeyError as exc:
            raise HTTPException(404, "Call not found") from exc

    @app.post("/api/calls/{call_id}/turns")
    def turn(call_id: UUID, payload: Turn) -> CallRecord:
        try:
            return store.apply_turn(call_id.hex, payload.revision, payload.event, payload.text, payload.channel)
        except KeyError as exc:
            raise HTTPException(404, "Call not found") from exc
        except OutdatedTurn as exc:
            raise HTTPException(409, "Call changed; refresh before trying again") from exc
        except CallClosed as exc:
            raise HTTPException(409, "Call is closed") from exc

    @app.post("/api/transcribe")
    async def transcribe(request: Request) -> dict[str, str]:
        if os.getenv("ENABLE_LOCAL_WHISPER") != "1":
            raise HTTPException(503, "Local Whisper is disabled. Use browser speech or text.")
        if request.headers.get("x-studio-audio") != "1":
            raise HTTPException(400, "Missing audio request header")
        if request.headers.get("content-type", "").split(";", 1)[0] not in ACCEPTED_AUDIO:
            raise HTTPException(415, "Unsupported audio format")
        audio = bytearray()
        async for chunk in request.stream():
            audio.extend(chunk)
            if len(audio) > MAX_AUDIO_BYTES:
                raise HTTPException(413, "Audio turn exceeds 2 MB")
        if not audio:
            raise HTTPException(400, "No audio received")
        try:
            return {"text": await run_in_threadpool(transcribe_audio, bytes(audio))}
        except ImportError as exc:
            raise HTTPException(503, "Install requirements-voice.txt to enable local Whisper") from exc
        except Exception as exc:
            logging.getLogger(__name__).exception("Local transcription failed")
            raise HTTPException(503, "Local transcription failed. Check the server log or use text.") from exc

    return app


app = create_app()
