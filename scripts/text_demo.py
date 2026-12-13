"""Book the first open demo slot over HTTP, with no mic or API keys."""

from __future__ import annotations

import argparse
import json
from typing import TYPE_CHECKING, cast
from urllib.request import Request, urlopen

if TYPE_CHECKING:
    from booking_agent.schema import CallRecord


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    def call_api(path: str, method: str = "GET", payload: dict[str, str | int] | None = None) -> CallRecord:
        body = None if payload is None else json.dumps(payload).encode()
        request = Request(
            args.base_url.rstrip("/") + path, method=method, data=body, headers={"Content-Type": "application/json"}
        )
        with urlopen(request, timeout=10) as response:
            return cast("CallRecord", json.load(response))

    record = call_api("/api/calls", "POST")
    if not record["available_slots"]:
        raise SystemExit("No open demo slots. Start the server with a fresh BOOKING_DB path.")
    path = f"/api/calls/{record['call_id']}"
    print("Agent:", record["transcript"][-1]["text"])
    for text in (f"option {record['available_slots'][0]['number']}", "yes"):
        print("Caller:", text)
        record = call_api(path + "/turns", "POST", {"revision": record["revision"], "text": text})
        print("Agent:", record["transcript"][-1]["text"])
    saved = call_api(path)
    assert saved == record and saved["state"] == "booked" and saved["booking"]
    print(f"Saved: {saved['state']} | {len(saved['transcript'])} turns | {saved['booking']['id']}")
    print("Call record:", args.base_url.rstrip("/") + path)


if __name__ == "__main__":
    main()
