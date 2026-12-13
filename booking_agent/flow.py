"""Pure booking state machine: audio and persistence are deliberately outside it."""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Literal

Event = Literal["utterance", "silence"]


class State(str, Enum):
    CHOOSE = "choose_slot"
    CONFIRM = "confirm_slot"
    BOOKED = "booked"
    ENDED = "ended"


TERMINAL = {State.BOOKED, State.ENDED}
GREETING = "Welcome to Studio Desk. To book a 30-minute studio visit, pick an option from the open slots on screen. Say or type its number."


@dataclass(frozen=True)
class Slot:
    id: str
    number: int
    starts_at: str
    label: str


@dataclass(frozen=True)
class Transition:
    state: State
    reply: str
    selected_slot_id: str | None = None
    book_slot_id: str | None = None
    silent_turns: int = 0


WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
ORDINALS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
}
YES = {
    "yes",
    "yes please",
    "confirm",
    "confirm booking",
    "yes confirm",
    "yes book it",
    "book it",
    "yes that works",
    "yes please confirm",
    "go ahead",
    "that works",
}
CANCEL = {
    "cancel",
    "cancel call",
    "cancel booking",
    "stop",
    "goodbye",
    "nevermind",
    "never mind",
    "no thanks",
    "no thank you",
    "end call",
}
CHANGE = {
    "no",
    "change",
    "change slot",
    "change my mind",
    "i changed my mind",
    "different slot",
    "another slot",
    "start over",
    "no change",
    "no change slot",
}


def parse_option(text: str) -> int | None:
    token = (
        r"[1-9]|one|two|three|four|five|six|seven|eight|nine|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth"
    )
    direct = re.fullmatch(rf"(?:option )?(?:number )?({token})(?: option)?(?: please)?", text)
    named = re.findall(rf"\b(?:option|number) ({token})\b", text)
    switched = re.fullmatch(rf"(?:change|switch|move) (?:to )?({token})(?: please)?", text)
    if len(named) > 1:
        return None
    match = direct or switched
    value = match.group(1) if match else (named[0] if named else None)
    if value is None:
        return None
    return int(value) if value.isdigit() else WORDS.get(value, ORDINALS.get(value))


def step(
    state: State, selected: str | None, silent_turns: int, event: Event, text: str, available: list[Slot]
) -> Transition:
    if state in TERMINAL:
        raise ValueError("Call is already closed")
    if event == "silence":
        if silent_turns >= 1:
            return Transition(
                State.ENDED, "I still can't hear you, so I'll end the call. Nothing was booked.", silent_turns=2
            )
        hint = (
            "Say yes to confirm or choose another option."
            if state == State.CONFIRM
            else "Say or type an available option number."
        )
        return Transition(state, "I didn't hear anything. " + hint, selected, silent_turns=1)

    normalized = " ".join(re.findall(r"[a-z0-9']+", text.lower()))
    if normalized in CANCEL:
        return Transition(State.ENDED, "Call ended. Nothing was booked.")
    by_id = {slot.id: slot for slot in available}
    if state == State.CONFIRM and normalized in YES:
        if selected not in by_id:
            return Transition(
                State.CHOOSE,
                "That slot was just taken. Pick another available option."
                if available
                else "That slot was just taken and no others are available. Nothing was booked. Say end call to finish.",
            )
        confirmed = by_id[selected]
        return Transition(
            State.BOOKED, f"Confirmed. Your studio visit is booked for {confirmed.label}.", selected, selected
        )
    if state == State.CONFIRM and normalized in CHANGE:
        return Transition(State.CHOOSE, "No booking was made. Pick another available option.")
    number = parse_option(normalized)
    if number is not None:
        slot = next((item for item in available if item.number == number), None)
        if slot is None:
            return Transition(
                State.CHOOSE,
                "That option isn't available. Pick one of the listed options."
                if available
                else "No slots are available. Nothing was booked. Say end call to finish.",
            )
        return Transition(
            State.CONFIRM, f"Option {slot.number}: {slot.label}. Say yes to book it, or choose another option.", slot.id
        )
    if not available and state == State.CHOOSE:
        return Transition(
            State.CHOOSE, "There are no open slots right now. Nothing was booked. Say end call to finish."
        )
    return Transition(
        state,
        "Say yes to confirm, choose another option, or say end call."
        if state == State.CONFIRM
        else "I didn't get an available option number. Try saying option one, or choose a listed slot.",
        selected,
    )
