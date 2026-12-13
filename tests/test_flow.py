import pytest

from booking_agent.flow import Slot, State, step

SLOTS = [
    Slot("slot-1", 1, "2030-02-06T10:30:00+05:30", "Wednesday at 10:30 AM IST"),
    Slot("slot-2", 2, "2030-02-06T14:00:00+05:30", "Wednesday at 2:00 PM IST"),
]


def test_happy_path_requires_confirmation():
    proposed = step(State.CHOOSE, None, 0, "utterance", "Option one, please.", SLOTS)
    assert proposed.state is State.CONFIRM
    assert proposed.book_slot_id is None
    assert proposed.selected_slot_id == "slot-1"
    booked = step(proposed.state, proposed.selected_slot_id, 0, "utterance", "Yes!", SLOTS)
    assert booked.state is State.BOOKED
    assert booked.book_slot_id == "slot-1"


def test_slot_taken_at_confirmation():
    result = step(State.CONFIRM, "slot-1", 0, "utterance", "yes", SLOTS[1:])
    assert result.state is State.CHOOSE
    assert result.book_slot_id is None and result.selected_slot_id is None
    assert "just taken" in result.reply


def test_caller_changes_their_mind():
    switched = step(State.CONFIRM, "slot-1", 0, "utterance", "Option two instead.", SLOTS)
    assert switched.state is State.CONFIRM
    assert switched.selected_slot_id == "slot-2"
    assert switched.book_slot_id is None
    assert step(switched.state, switched.selected_slot_id, 0, "utterance", "Yes", SLOTS).book_slot_id == "slot-2"


def test_caller_goes_silent_and_nothing_is_booked():
    first = step(State.CONFIRM, "slot-1", 0, "silence", "", SLOTS)
    assert first.state is State.CONFIRM and first.selected_slot_id == "slot-1"
    assert first.silent_turns == 1
    second = step(first.state, first.selected_slot_id, first.silent_turns, "silence", "", SLOTS)
    assert second.state is State.ENDED and second.book_slot_id is None


@pytest.mark.parametrize("text", ["yes but no", "do not confirm", "option one or option two"])
def test_ambiguous_confirmation_never_books(text):
    assert step(State.CONFIRM, "slot-1", 0, "utterance", text, SLOTS).book_slot_id is None


def test_speech_resets_silence_and_cancel_closes():
    result = step(State.CONFIRM, "slot-1", 1, "utterance", "no", SLOTS)
    assert result.state is State.CHOOSE and result.silent_turns == 0
    canceled = step(result.state, None, 0, "utterance", "cancel", SLOTS)
    assert canceled.state is State.ENDED and canceled.book_slot_id is None


def test_unavailable_switch_clears_previous_offer():
    unavailable = step(State.CONFIRM, "slot-1", 0, "utterance", "option two", SLOTS[:1])
    assert unavailable.state is State.CHOOSE and unavailable.selected_slot_id is None
    assert step(unavailable.state, None, 0, "utterance", "yes", SLOTS[:1]).book_slot_id is None
