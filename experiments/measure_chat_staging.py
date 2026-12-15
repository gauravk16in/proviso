"""Measure the local HTTPS application path with a delayed fake Gemini response."""
import asyncio
import json
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from proviso_app import chat_model, pilot_accounts
from proviso_app.server import app
from proviso_app.private_matters import database

ORIGIN = "https://staging.example.test"
NDA = Path(__file__).resolve().parents[1] / "verification/ask-qa/fixtures/A-base-nda.txt"


async def mocked_provider(*args):
    await asyncio.sleep(0.15)
    return '{"status":"answer","statements":[{"text":"All cited consultant conditions apply.","kind":"contract","evidence":[1,2,3]}]}'


async def measure():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as client:
        login = await client.post("/api/private/account/login", json={"username": "staging", "password": "test-only strong fixture passphrase"})
        login.raise_for_status()
        then = time.perf_counter()
        upload = await client.post("/api/private/chat/documents", params={"name": NDA.name},
                                   headers={"Content-Type": "application/octet-stream"}, content=NDA.read_bytes())
        elapsed = round((time.perf_counter() - then) * 1000, 1)
        upload.raise_for_status()
        document = upload.json()
        base = f"/api/private/matters/{document['matter_id']}/documents/{document['document_id']}/versions/1"
        question = {"message": "Can we share with a consultant?", "chat": True}

        async def ask():
            start = time.perf_counter()
            response = await client.post(base + "/ask", json=question)
            return response.status_code, (time.perf_counter() - start) * 1000

        results = []
        for concurrency in (1, 5):
            runs = await asyncio.gather(*(ask() for _ in range(concurrency)))
            success = [latency for status, latency in runs if status == 200]
            results.append({
                "concurrent_requests": concurrency,
                "statuses": [status for status, _ in runs],
                "successful_median_ms": round(statistics.median(success), 1) if success else None,
            })
        assert results[0]["statuses"] == [200], results
        assert sorted(results[1]["statuses"]) == [200, 200, 429, 429, 429], results
        return {"target": "In-process hosted application path; synthetic data; mocked 150ms provider",
                "upload_to_ready_ms": elapsed, "questions": results}


def main():
    with TemporaryDirectory(prefix="proviso-chat-load-") as temp, patch.dict("os.environ", {
        "PROVISO_HOSTED_CHAT": "1", "PROVISO_PUBLIC_ORIGIN": ORIGIN,
        "PROVISO_GEMINI_MODEL": "gemini-test-model", "GEMINI_API_KEY": "no-live-key",
        "PROVISO_MATTERS_DB": str(Path(temp) / "load.sqlite"),
    }), patch.object(chat_model, "provider", mocked_provider):
        with database(write=True) as connection:
            pilot_accounts.add_account(connection, "staging", "test-only strong fixture passphrase")
        print(json.dumps(asyncio.run(measure()), indent=2))


if __name__ == "__main__":
    main()
