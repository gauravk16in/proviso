from pathlib import Path
import json

from fastapi.testclient import TestClient

from experiments.eval_pilot_evidence import score
from proviso_app.nda_ask import review
from proviso_app.server import app
from proviso_app import pilot_accounts
from proviso_app.private_matters import database
from proviso_app.tests.test_private_matters import upload

PASSWORD = "fixture-only secure passphrase"
NDA = b"2. The recipient must not disclose confidential material to external advisers without written consent."
AMENDMENT = b"Section 2 is replaced as follows: The recipient must obtain written consent before disclosure."


def test_retrieval_development_regressions():
    path = Path(__file__).resolve().parents[2] / "evaluation" / "pilot_development.json"
    for case in json.loads(path.read_text()):
        result = score(case, review)
        assert result["both"] and not result["extraneous"], (case["id"], result)


def test_account_matter_review_and_deletion_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_PILOT", "1")
    monkeypatch.setenv("PROVISO_DEMO", "1")
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "pilot.sqlite3"))
    with database(write=True) as connection:
        for username in ("owner", "reviewer", "outsider"):
            pilot_accounts.add_account(connection, username, PASSWORD)
    with TestClient(app) as owner, TestClient(app) as reviewer, TestClient(app) as outsider, TestClient(app) as guest:
        assert guest.post("/api/private/session").status_code == 204
        assert guest.get("/api/private/matters").status_code == 401
        assert guest.get("/api/documents").status_code == 404
        assert owner.post("/api/private/account/login", json={"username": "owner", "password": "wrong"}).status_code == 401
        for browser, username in ((owner, "owner"), (reviewer, "reviewer"), (outsider, "outsider")):
            response = browser.post("/api/private/account/login", json={"username": username, "password": PASSWORD})
            assert response.status_code == 204
            assert "HttpOnly" in response.headers["set-cookie"]
            assert "SameSite=strict" in response.headers["set-cookie"]
        assert owner.post("/api/private/matters", headers={"Origin": "https://example.org"}, json={"name": "Wrong"}).status_code == 403
        matter = owner.post("/api/private/matters", json={"name": "Pilot matter"}).json()["id"]
        prefix = f"/api/private/matters/{matter}"
        nda = upload(owner, matter, "NDA.txt", NDA).json()
        amendment = upload(owner, matter, "Amendment.txt", AMENDMENT).json()
        upload(owner, matter, "Amendment revised.txt", AMENDMENT + b" Applies to source code.", amendment["document_id"])
        path = f"{prefix}/documents/{nda['document_id']}/versions/1"
        amend_path = f"{prefix}/documents/{amendment['document_id']}"
        question = {"message": "May the recipient disclose source code to outside advisers?",
                    "amendment": {"document_id": amendment["document_id"], "revision": 1}}
        assert reviewer.get(path).status_code == 404
        assert owner.post(prefix + "/reviewers", json={"username": "reviewer"}).status_code == 204
        assert reviewer.get(path).status_code == 200
        assert reviewer.get("/api/private/ask-documents").json()
        assert upload(reviewer, matter, "No.txt", NDA).status_code == 403
        assert reviewer.delete(amend_path).status_code == 403
        assert outsider.get(path + "/original").status_code == 404
        assert outsider.get(path + "/source/first").status_code == 404
        assert outsider.post(path + "/ask", json=question).status_code == 404
        assert not outsider.get("/api/private/ask-documents").json()
        result = reviewer.post(path + "/ask", json=question).json()
        review_id = result["review_id"]
        saved = reviewer.post(path + "/reviews", json={**question, "review_id": review_id})
        assert saved.status_code == 200
        review_path = f"{prefix}/reviews/{review_id}"
        decided = reviewer.put(review_path + "/findings/0", json={
            "disposition": "correct", "expected_revision": 0,
            "note": "Check the applicable written consent.",
        })
        assert decided.json()["history"][0]["actor"] == "reviewer"
        assert reviewer.get(review_path + "/report").status_code == 200
        assert outsider.get(review_path + "/report").status_code == 404
        assert owner.delete(prefix + "/reviewers/reviewer").status_code == 204
        assert reviewer.get(review_path + "/report").status_code == 404
        assert owner.delete(amend_path).status_code == 204
        assert owner.get(amend_path + "/versions/1/original").status_code == 404
        assert owner.get(amend_path + "/versions/2").status_code == 404
        assert owner.get(review_path).status_code == 404
        assert owner.get(review_path + "/report").status_code == 404
        assert owner.get(path).status_code == 200
        assert owner.post("/api/private/account/logout").status_code == 204
        assert owner.get(prefix).status_code == 401
    with database() as connection:
        assert connection.execute("SELECT COUNT(*) FROM private_review_events").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM private_review_actors").fetchone()[0] == 0
