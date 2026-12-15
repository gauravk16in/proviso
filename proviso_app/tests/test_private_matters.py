from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from proviso_app.server import app


def pdf_with_two_pages():
    writer = PdfWriter()
    for text in (
        b"1. The recipient shall protect confidential information.",
        b"2. This duty survives termination for three years.",
    ):
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 40 700 Td (" + text + b") Tj ET")
        page.replace_contents(stream)
    target = BytesIO()
    writer.write(target)
    return target.getvalue()


def upload(client, matter, name, body, document=None):
    params = {"name": name}
    if document:
        params["document_id"] = document
    return client.post(
        f"/api/private/matters/{matter}/documents", params=params, content=body,
        headers={"Content-Type": "application/octet-stream"},
    )


def test_versioned_upload_keeps_original_and_page_spans(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matters.sqlite3"))
    body = pdf_with_two_pages()
    with TestClient(app) as client:
        assert client.post("/api/private/session").status_code == 204
        matter = client.post("/api/private/matters", json={"name": "Vendor NDA"}).json()["id"]
        old = upload(client, matter, "initial.pdf", body).json()
        doc = old["document_id"]
        again = upload(client, matter, "initial.pdf", body).json()
        assert again == old
        revised = upload(client, matter, "updated.txt", b"The duty survives termination for four years.", doc).json()
        assert revised["revision"] == 2
        assert revised["digest"] != old["digest"]
        cookies = client.cookies

    with TestClient(app, cookies=cookies) as reopened:
        endpoint = f"/api/private/matters/{matter}/documents/{doc}/versions/1"
        response = reopened.get(endpoint)
        assert response.status_code == 200
        assert response.json()["digest"] == old["digest"]
        page = response.json()["pages"][1]
        assert page["number"] == 2
        assert page["spans"] == [{
            "id": 0, "start": 0, "end": 50, "text": "2. This duty survives termination for three years.",
        }]
        original = reopened.get(endpoint + "/original")
        assert original.content == body
        assert original.headers["content-disposition"].startswith("attachment")
        bad = upload(reopened, matter, "scanned.pdf", b"")
        assert bad.status_code == 400
        assert len(reopened.get(f"/api/private/matters/{matter}").json()["versions"]) == 2


def test_matter_scope_applies_to_reads_downloads_and_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matters.sqlite3"))
    content = b"The document contains the first private test clause."
    with TestClient(app) as owner, TestClient(app) as visitor:
        assert visitor.get("/api/private/matters").status_code == 401
        assert owner.post("/api/private/session").status_code == 204
        assert visitor.post("/api/private/session").status_code == 204
        matter_url = "/api/private/matters"
        matter = owner.post(matter_url, json={"name": "First matter"}).json()["id"]
        other = owner.post(matter_url, json={"name": "Second matter"}).json()["id"]
        doc = upload(owner, matter, "nda.txt", content).json()["document_id"]
        version_path = f"/documents/{doc}/versions/1"
        assert visitor.get(matter_url).json() == []
        assert visitor.get(f"{matter_url}/{matter}").status_code == 404
        assert visitor.get(f"{matter_url}/{matter}{version_path}").status_code == 404
        assert visitor.get(f"{matter_url}/{matter}{version_path}/original").status_code == 404
        assert owner.get(f"{matter_url}/{other}{version_path}").status_code == 404
        assert upload(visitor, matter, "new.txt", content, doc).status_code == 404
        assert upload(owner, other, "new.txt", content, doc).status_code == 404
        assert not any(item["title"] == "nda.txt" for item in owner.get("/api/documents").json())


def test_ask_finds_rule_and_linked_exceptions_on_exact_revision(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matters.sqlite3"))
    contract = (
        '1. “Confidential Information” means nonpublic project materials.\n'
        '2. The recipient shall not disclose Confidential Information except as allowed by §7.\n'
        '3. The recipient must return materials upon request unless a backup is required.\n'
        '4. Confidentiality survives termination for two years, subject to Section 5.\n'
        '5. Confidentiality does not apply to information already publicly available.\n'
        '7. The recipient may disclose information to an adviser with a need to know, subject to Clause 8.\n'
        '8. The adviser must sign a confidentiality undertaking, subject to Schedule A.\n'
        '9. Notwithstanding Section 2, disclosure under a court order is permitted.'
    )
    with TestClient(app) as client, TestClient(app) as other:
        for browser in (client, other):
            browser.post("/api/private/session")
        matter = client.post("/api/private/matters", json={"name": "Review"}).json()["id"]
        first = upload(client, matter, "agreement.txt", contract.encode()).json()
        doc = first["document_id"]
        path = f"/api/private/matters/{matter}/documents/{doc}/versions/1"
        question = {"message": "Can I share the materials with my advisers?"}
        response = client.post(path + "/ask", json=question)
        assert response.status_code == 200, response.text
        result = response.json()
        groups = {group["section"]: group for group in result["groups"]}
        assert groups["2"]["label"].startswith("Governing wording")
        assert all(groups[key]["label"] == "Condition or exception" for key in ("7", "8", "9"))
        assert groups["1"]["label"] == "Referenced definition"
        assert "3" not in groups
        assert any("Schedule A" in limitation for limitation in result["limitations"])
        evidence = groups["7"]["passages"][0]
        cited = client.get(path + "/source/" + evidence["key"]).json()["evidence"]
        assert cited["document"]["sha256"] == first["digest"]
        assert cited["node"]["text"] == contract[evidence["start"]:evidence["end"]]
        assert cited["node"]["page"] == 1
        assert client.get(path + "/source/p99s0").status_code == 404
        assert other.get(path + "/source/" + evidence["key"]).status_code == 404
        assert other.post(path + "/ask", json=question).status_code == 404
        assert other.get("/api/private/ask-documents").json() == []
        assert client.get("/api/private/ask-documents").json()[0]["document_id"] == doc

        revised = upload(client, matter, "revised.txt", contract.replace("need to know", "written authorization").encode(), doc)
        assert revised.json()["revision"] == 2
        assert client.post(path + "/ask", json=question).json() == result
        revision_two = client.post(path[:-1] + "2/ask", json=question).json()
        assert revision_two["document"]["sha256"] != first["digest"]
        assert "written authorization" in str(revision_two["groups"])
        combined = client.post(path + "/ask", json={"message": "Can I disclose information after termination?"}).json()
        assert {"2", "4", "7"} <= {group["section"] for group in combined["groups"]}
        followup = client.post(path + "/ask", json={
            "message": "Which exceptions apply?", "previous_question": question["message"],
        }).json()
        assert any(group["section"] == "7" for group in followup["groups"])
        assert client.post(path + "/ask", json={"message": "Should I sign this?"}).json()["groups"] == []

        missing = client.post(path + "/ask", json={"message": "What does clause 10 require?"}).json()
        assert missing["groups"] == []
        assert "§10" in missing["limitations"][0]


def test_ask_compares_amendment_timing_and_exact_citations(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matters.sqlite3"))
    nda = ('2. The recipient shall not disclose Confidential Information except to advisers with a need to know.\n'
           '9. Notices must be sent by post.')
    replacement = (
        '1. This amendment takes effect on January 15, 2027.\n'
        '2. Section 2 is replaced in its entirety as follows: The recipient may disclose source code to advisers '
        'only if the discloser gives written consent.'
    )
    with TestClient(app) as client, TestClient(app) as other:
        client.post("/api/private/session")
        other.post("/api/private/session")
        matter = client.post("/api/private/matters", json={"name": "Contract review"}).json()["id"]
        cross_matter = client.post("/api/private/matters", json={"name": "Other matter"}).json()["id"]
        base = upload(client, matter, "NDA.txt", nda.encode()).json()
        amendment = upload(client, matter, "Executed Amendment.txt", replacement.encode()).json()
        prefix = f"/api/private/matters/{matter}/documents/"
        base_path = prefix + base["document_id"] + "/versions/1"
        query = {
            "message": "Can I disclose source code to an adviser?",
            "amendment": {"document_id": amendment["document_id"], "revision": 1},
        }

        before = client.post(base_path + "/ask", json={**query, "review_on": "2027-01-14"}).json()
        assert "review the original wording" in before["summary"]
        no_date = client.post(base_path + "/ask", json=query).json()
        assert "Choose a review date" in no_date["summary"]
        after = client.post(base_path + "/ask", json={**query, "review_on": "2027-01-15"}).json()
        assert "read the amended wording" in after["summary"]
        groups = {group["label"]: group for group in after["groups"]}
        assert groups["Original wording"]["passages"][0]["text"] == nda.splitlines()[0]
        assert groups["Amendment replaces"]["section"] == "2"
        assert groups["Amendment effective date"]["passages"][0]["text"] == replacement.splitlines()[0]
        assert groups["Amendment replaces"]["document"]["sha256"] == amendment["digest"]
        quote = groups["Amendment replaces"]["passages"][0]
        source_path = prefix + amendment["document_id"] + "/versions/1/source/" + quote["key"]
        fetched = client.get(source_path).json()["evidence"]
        assert fetched["document"]["id"] == amendment["document_id"]
        assert fetched["node"]["text"] == replacement[quote["start"]:quote["end"]]
        assert other.get(source_path).status_code == 404
        assert other.post(base_path + "/ask", json=query).status_code == 404
        outside = upload(client, cross_matter, "Outside.txt", (replacement + "\nSchedule A.").encode()).json()
        assert client.post(base_path + "/ask", json={
            **query, "amendment": {"document_id": outside["document_id"], "revision": 1},
        }).status_code == 404
        assert client.post(base_path + "/ask", json={
            **query, "amendment": {"document_id": base["document_id"], "revision": 1},
        }).status_code == 400
        newer = upload(client, matter, "Amendment v2.txt", replacement.replace("written", "notarized").encode(),
                       amendment["document_id"]).json()
        assert newer["revision"] == 2
        assert client.post(base_path + "/ask", json=query).json() == no_date


def test_ask_amendment_leaves_unresolved_scope_open(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matters.sqlite3"))
    nda = (b"2. The recipient must not disclose confidential materials to third parties.\n"
           b"9. Notices must be sent by post.")
    with TestClient(app) as client:
        client.post("/api/private/session")
        matter = client.post("/api/private/matters", json={"name": "Test matter"}).json()["id"]
        base = upload(client, matter, "NDA.txt", nda).json()
        path = f"/api/private/matters/{matter}/documents/{base['document_id']}/versions/1/ask"

        def compare_upload(name, content):
            doc = upload(client, matter, name, content.encode()).json()
            response = client.post(path, json={
                "message": "Can I disclose the confidential materials to an adviser?",
                "amendment": {"document_id": doc["document_id"], "revision": doc["revision"]},
                "review_on": "2027-01-15",
            })
            assert response.status_code == 200, response.text
            return response.json()

        unrelated = compare_upload("Notices.txt", "Section 9 is replaced as follows: Notices may be sent by email.")
        assert "changes other identified sections" in unrelated["summary"]
        assert any(g["label"] == "Amendment to another section" and g["section"] == "9" for g in unrelated["groups"])
        ambiguous = compare_upload("Disclosure memo.txt", "The parties will reconsider the disclosure permissions for advisers.")
        assert "couldn’t determine" in ambiguous["summary"]
        assert any(g["label"] == "Potentially relevant amendment wording" for g in ambiguous["groups"])
        missing = compare_upload("Missing clause.txt", (
            "Section 8 is replaced as follows: The recipient must obtain consent to disclose materials to an adviser."
        ))
        assert "couldn’t determine" in missing["summary"]
        assert any(g["label"] == "Unresolved amendment wording" and g["section"] == "8" for g in missing["groups"])
        conditional = compare_upload("Consent.txt", (
            "This amendment is effective upon signature by both parties.\n"
            "Section 2 is amended to add the following:\n"
            "2. The recipient must obtain written consent before disclosing source code to advisers."
        ))
        assert "depends on when the change took effect" in conditional["summary"]
        groups = {g["label"]: g for g in conditional["groups"]}
        assert len(groups["Amendment adds or qualifies"]["passages"]) == 2
        assert "signature by both parties" in groups["Condition on effectiveness"]["passages"][0]["text"]
        mixed = compare_upload("Multiple changes.txt", (
            "This Amendment is effective on 2027-01-01.\n"
            "Section 2 is replaced as follows: The recipient may disclose information only with consent.\n"
            "The parties will revisit other disclosure permissions for advisers under the NDA."
        ))
        assert "outcome remains open" in mixed["summary"]


def test_uploaded_ask_keeps_uppercase_wrapped_condition_and_focused_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVISO_MATTERS_DB", str(tmp_path / "matter.sqlite3"))
    # Preserve the per-line trailing spaces from text-based PDF extraction.
    nda = "\n".join((
        "2. The Recipient must not disclose Confidential Information without written approval, ",
        "except that contractors with a need to know may receive it under the ",
        "NDA if they sign an undertaking. The Recipient remains responsible for compliance. ",
        "3. Exclusions. This NDA excludes Confidential Information that enters the public domain. ",
        "4. Compelled disclosure. The Recipient may disclose Confidential Information under a court order. ",
    )).encode()
    with TestClient(app) as client:
        client.post("/api/private/session").raise_for_status()
        matter = client.post("/api/private/matters", json={"name": "Wrapped provision"}).json()["id"]
        document = upload(client, matter, "NDA.txt", nda).json()["document_id"]
        base = f"/api/private/matters/{matter}/documents/{document}/versions/1"
        result = client.post(base + "/ask", json={"message": "Can we share confidential information with a contractor?"})
        assert result.status_code == 200
        groups = result.json()["groups"]
        assert [g["section"] for g in groups] == ["2"]
        passages = groups[0]["passages"]
        assert passages[-1]["text"].startswith("NDA if they sign an undertaking.")
        cited = client.get(base + "/source/" + passages[-1]["key"]).json()["evidence"]["node"]
        assert cited["text"] == passages[-1]["text"]
        assert cited["start"] == passages[-1]["start"] and cited["end"] == passages[-1]["end"]
        broad = client.post(base + "/ask", json={"message": "What are the exceptions to confidentiality?"}).json()
        assert {"3", "4"} <= {g["section"] for g in broad["groups"]}
