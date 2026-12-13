from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from booking_agent.app import create_app


def send(client, call, text="", event="utterance"):
    response = client.post(
        f"/api/calls/{call['call_id']}/turns",
        json={
            "revision": call["revision"],
            "text": text,
            "event": event,
            "channel": "text",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_booking_and_transcript_survive_restart(tmp_path):
    db = tmp_path / "demo.sqlite3"
    with TestClient(create_app(db)) as client:
        call = client.post("/api/calls").json()
        call = send(client, call, "option one")
        call = send(client, call, "option two")
        call = send(client, call, "yes")
        assert call["state"] == "booked"
        assert call["booking"]["slot_id"] == "slot-2"
        assert "slot-2" not in {slot["id"] for slot in call["available_slots"]}
        assert [line["text"] for line in call["transcript"] if line["speaker"] == "caller"] == [
            "option one",
            "option two",
            "yes",
        ]
    with TestClient(create_app(db)) as client:
        assert client.get(f"/api/calls/{call['call_id']}").json() == call
        new_call = client.post("/api/calls").json()
        assert "slot-2" not in {slot["id"] for slot in new_call["available_slots"]}


def test_two_concurrent_confirmations_produce_exactly_one_booking(tmp_path):
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        a = send(client, client.post("/api/calls").json(), "option one")
        b = send(client, client.post("/api/calls").json(), "option one")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(send, client, call, "yes") for call in [a, b]]
            outcomes = [f.result() for f in futures]
        assert sorted(result["state"] for result in outcomes) == ["booked", "choose_slot"]
        winner = next(result for result in outcomes if result["booking"])
        loser = next(result for result in outcomes if not result["booking"])
        assert winner["booking"]["slot_id"] == "slot-1"
        assert "just taken" in loser["transcript"][-1]["text"]
        assert send(client, send(client, loser, "option two"), "yes")["booking"]["slot_id"] == "slot-2"


def test_silence_stale_revision_closed_call_and_validation(tmp_path):
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        call = client.post("/api/calls").json()
        path = f"/api/calls/{call['call_id']}/turns"
        assert client.post(path, json={"revision": 0, "text": "   "}).status_code == 422
        call = send(client, call, event="silence")
        assert client.post(path, json={"revision": 0, "text": "option one"}).status_code == 409
        call = send(client, call, event="silence")
        assert call["state"] == "ended" and call["booking"] is None
        assert len(call["transcript"]) == 5
        assert client.post(path, json={"revision": call["revision"], "text": "option one"}).status_code == 409


def test_local_audio_route_rejects_unavailable_and_invalid_payloads(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        monkeypatch.delenv("ENABLE_LOCAL_WHISPER", raising=False)
        headers = {"Content-Type": "audio/wav", "X-Studio-Audio": "1"}
        assert client.post("/api/transcribe", headers=headers, content=b"initial").status_code == 503
        monkeypatch.setenv("ENABLE_LOCAL_WHISPER", "1")
        assert client.post("/api/transcribe", content=b"ignored").status_code == 400
        assert client.post("/api/transcribe", headers=headers).status_code == 400
        assert client.post("/api/transcribe", headers=headers, content=b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
        assert client.post("/api/transcribe", headers={"X-Studio-Audio": "1"}, content=b"x").status_code == 415


def test_health_check_reports_missing_schema(tmp_path):
    db = tmp_path / "demo.sqlite3"
    with TestClient(create_app(db)) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        db.unlink()
        assert client.get("/healthz").status_code == 503
