"""Shared types for persistence snapshots and the HTTP contract."""

from typing import Literal

from typing_extensions import TypedDict

from .flow import State

Channel = Literal["text", "browser-speech", "local-whisper"]
Speaker = Literal["agent", "caller"]


class TurnRecord(TypedDict):
    speaker: Speaker
    text: str
    channel: Channel | Literal["system"]
    at: str


class BookingRecord(TypedDict):
    id: str
    slot_id: str
    created_at: str
    starts_at: str
    label: str


class SlotRecord(TypedDict):
    id: str
    number: int
    starts_at: str
    label: str


class CallRecord(TypedDict):
    call_id: str
    state: State
    selected_slot_id: str | None
    revision: int
    created_at: str
    updated_at: str
    booking: BookingRecord | None
    available_slots: list[SlotRecord]
    transcript: list[TurnRecord]
