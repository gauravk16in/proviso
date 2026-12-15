from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from proviso_app.server import app
from proviso_app.tests.test_private_matters import upload


NDA = "2. The recipient shall not disclose Confidential Information except to an adviser with a need to know."
AMENDMENT = (
    "Section 2 is replaced as follows: The recipient may disclose information to an adviser only with written consent."
)
QUESTION = "Can I disclose the information to an adviser?"


class SourceLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if "view=contracts" in href:
                self.sources.append(parse_qs(urlsplit(href).query))


def test_reviewer_decisions_are_versioned_and_export_exact_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "private.sqlite3"))

    with TestClient(app) as client, TestClient(app) as visitor:
        client.post("/api/private/session")
        visitor.post("/api/private/session")
        matter = client.post("/api/private/matters", json={"name": "Vendor review"}).json()["id"]
        other_matter = client.post("/api/private/matters", json={"name": "Another matter"}).json()["id"]
        prefix = f"/api/private/matters/{matter}"
        nda = upload(client, matter, "Vendor NDA.txt", NDA.encode()).json()
        amendment = upload(client, matter, "First amendment.txt", AMENDMENT.encode()).json()
        revision_url = f"{prefix}/documents/{nda['document_id']}/versions/1"
        request = {"message": QUESTION, "amendment": {"document_id": amendment["document_id"], "revision": 1}}
        result = client.post(revision_url + "/ask", json=request).json()
        review_id = result["review_id"]
        assert client.get(prefix + "/reviews").json() == []
        assert client.post(revision_url + "/reviews", json={
            **request, "message": "What is confidential information?", "review_id": review_id,
        }).status_code == 409
        save = {**request, "review_id": review_id}
        saved = client.post(revision_url + "/reviews", json=save).json()
        assert saved["id"] == review_id
        assert saved["history"] == []
        assert saved["snapshot"]["answer"]["groups"] == result["groups"]
        assert client.post(revision_url + "/reviews", json=save).json() == saved
        assert client.get(prefix + "/reviews").json()[0]["question"] == QUESTION

        report_path = f"{prefix}/reviews/{review_id}"
        draft = client.get(report_path + "/report")
        assert "Awaiting review" in draft.text
        assert draft.headers["content-disposition"].endswith(".html\"")
        assert visitor.get(report_path).status_code == 404
        assert visitor.get(report_path + "/report").status_code == 404
        assert visitor.put(report_path + "/findings/1", json={"expected_revision": 0, "disposition": "accept"}).status_code == 404
        assert client.get(report_path.replace(matter, other_matter)).status_code == 404

        citations = [entry["number"] for entry in saved["sources"]]
        decision_path = report_path + "/findings/1"
        decision = {
            "expected_revision": 0, "disposition": "correct", "note": "Verify consent <before> disclosure.",
            "citations": citations,
        }
        assert client.put(decision_path, json={**decision, "citations": [999]}).status_code == 422
        assert client.put(decision_path, json={**decision, "note": "   "}).status_code == 422
        assert client.put(report_path + "/findings/99", json=decision).status_code == 404
        first = client.put(decision_path, json=decision).json()
        assert first["history"][0]["revision"] == 1
        assert client.put(decision_path, json=decision).json() == first
        assert client.put(decision_path, json={**decision, "note": "Stale change."}).status_code == 409
        second = client.put(decision_path, json={
            **decision, "expected_revision": 1, "disposition": "reject", "note": "The selected text requires clarification.",
        }).json()
        assert second["snapshot"] == saved["snapshot"]
        assert [entry["revision"] for entry in second["history"]] == [1, 2]
        assert client.post(revision_url + "/ask", json=request).json() == result
        assert client.get(report_path).json() == second

        report = client.get(report_path + "/report")
        assert report.status_code == 200
        assert "Verify consent &lt;before&gt; disclosure." in report.text
        assert "The selected text requires clarification." in report.text
        assert "Earlier decisions" in report.text
        assert NDA in report.text
        assert AMENDMENT in report.text
        assert "Verify consent <before> disclosure." not in report.text
        links = SourceLinks()
        links.feed(report.text)
        assert {link["digest"][0] for link in links.sources} == {nda["digest"], amendment["digest"]}
        for link in links.sources:
            assert link["matter"] == [matter]
            assert link["revision"] == ["1"]
            url = f"{prefix}/documents/{link['document'][0]}/versions/1/source/p{link['page'][0]}s{link['span'][0]}"
            assert client.get(url).json()["evidence"]["document"]["sha256"] == link["digest"][0]

        upload(client, matter, "Vendor NDA revised.txt", NDA.replace("need to know", "clearance").encode(), nda["document_id"])
        assert client.get(report_path).json() == second
