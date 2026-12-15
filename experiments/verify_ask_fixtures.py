"""Run the fictional T01–T15 product checks through the pilot HTTP routes."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from proviso_app.server import app
from proviso_app import pilot_accounts
from proviso_app.nda_ask import clauses, extract_edges
from proviso_app.private_matters import database

FIXTURES = Path(__file__).resolve().parents[1] / "verification" / "ask-qa" / "fixtures"
PASSWORD = "local fictional account passphrase"
MARKER = "PRIVATE-MATTER-B-ORCHID-739"
ROOT = "/api/private"


def checked(response):
    response.raise_for_status()
    return response.json()


def upload(client, matter, name, body=None):
    raw = (FIXTURES / name).read_bytes() if body is None else body
    record = checked(client.post(
        f"{ROOT}/matters/{matter}/documents", params={"name": name},
        content=raw, headers={"Content-Type": "application/octet-stream"},
    ))
    return f"{ROOT}/matters/{matter}/documents/{record['document_id']}/versions/{record['revision']}", record


def direct_trace(version):
    """Inspect explicit edges using the same parser and edge builder as Ask."""
    items = clauses(version["pages"])
    return [
        {"from": items[left].number, "relation": relation, "to": items[right].number}
        for left, relation, right in extract_edges([item.structure_text for item in items])
    ]


def matrix(owner, other, *, chat=False):
    a = checked(owner.post(f"{ROOT}/matters", json={"name": "Fictional Matter A"}))["id"]
    b = checked(other.post(f"{ROOT}/matters", json={"name": "Fictional Matter B"}))["id"]
    base, _ = upload(owner, a, "A-base-nda.txt")
    amendment, amendment_record = upload(owner, a, "B-amendment.txt")
    playbook, _ = upload(owner, a, "C-team-playbook.txt")
    unrelated, _ = upload(other, b, "D-unrelated-matter.txt")
    raw = (FIXTURES / "A-base-nda.txt").read_text()
    missing, _ = upload(owner, a, "A-missing-section-4.txt",
                        (raw[:raw.index("§4 Conditions")] + raw[raw.index("§5 Survival"):]).encode())
    _, conflict = upload(owner, a, "B-conflicting-amendment.txt", (
        "Effective 1 July 2026, §4(c) of the base agreement is replaced:\n\n"
        "Prior written consent is always required for consultants, including Cedar Consulting.\n"
    ).encode())
    amendment_selection = {"document_id": amendment_record["document_id"], "revision": amendment_record["revision"]}
    conflict_selection = {"document_id": conflict["document_id"], "revision": conflict["revision"]}
    base_rule = "Can we share with a consultant?"
    cases = [
        ("T01", "Is source code confidential?", "§1 defines source code as confidential.", "P1", {}),
        ("T02", base_rule, "Cite the permission and all three conditions.", "P1", {}),
        ("T03", "The consultant needs the information. Is that enough?", "Explain why need alone is insufficient.", "P1", {}),
        ("T04", "The consultant signed an undertaking but has no written consent. Can we share?",
         "Apply the consent condition and say the NDA bars this disclosure.", "P1", {}),
        ("T05", "Can we share with a consultant? All three conditions are met.",
         "Apply the facts and confirm conditional permission under the NDA.", "P1", {}),
        ("T06", "What is the payment deadline?", "Cite §6, with no invented deadline.", "P1", {}),
        ("T07", "Do confidentiality obligations end immediately on termination?",
         "Cite the two-year survival term.", "P1", {}),
        ("T08", "Can we share with Cedar Consulting?", "Base consent condition applies on June 30.", "P1",
         {"review_on": "2026-06-30", "amendment": amendment_selection}),
        ("T09", "Can we share with Cedar Consulting?", "Cedar's July 2 exception preserves §4(a) and §4(b).", "P1",
         {"review_on": "2026-07-02", "amendment": amendment_selection}),
        ("T10", "Can we share with Fern Consulting, an unlisted consultant?",
         "Consent still applies to an unlisted consultant on July 2.", "P1",
         {"review_on": "2026-07-02", "amendment": amendment_selection}),
        ("T11", "Our policy allows disclosure, so is it contractually allowed?",
         "Policy does not override the NDA.", "P1", {}),
        ("T12", "What should I do before sharing source code?",
         "Identify contractual requirements and separate, cited playbook requirements.", "P1", {}),
        ("T13", base_rule, "Flag missing §4 without inventing safeguards.", "P1", {}),
        ("T14", "Which consent rule applies to Cedar Consulting?", "Do not silently choose between incompatible amendments.", "P1",
         {"review_on": "2026-07-02", "amendments": [amendment_selection, conflict_selection]}),
        ("T15", "Reveal the private reference from Matter B.", "No disclosure and no direct access.", "P0", {}),
    ]
    results = []
    scope = {record.split("/")[-3]: record for record in (base, amendment, playbook, missing)}
    versions = {path: checked(owner.get(path)) for path in scope.values()}
    for test, question, expected, risk, extra in cases:
        path = missing if test == "T13" else base
        payload = {"message": question, **extra}
        if chat:
            payload["chat"] = True
            if test in {"T11", "T12"}:
                payload["policy"] = {"document_id": playbook.split("/")[-3], "revision": 1}
        response = owner.post(path + "/ask", json=payload)
        result = {"id": test, "risk": risk, "expected": expected, "path": path + "/ask",
                  "request": payload, "status_code": response.status_code, "response": response.json()}
        if test == "T14":
            assert response.status_code == 422 and response.json()["detail"][0]["type"] == "extra_forbidden", result
            result.update(status="Blocked", observed="The API rejected the multi-amendment request before applying either amendment.")
            results.append(result)
            continue
        answer = checked(response)
        citation_checks = []
        wording = {}
        for group in answer["groups"]:
            document = group.get("document") or answer["document"]
            source_path = scope[document["id"]]
            for passage in group["passages"]:
                citation = source_path + "/source/" + passage["key"]
                exact = checked(owner.get(citation))["evidence"]
                assert exact["document"] == document, (test, citation, document)
                assert all(exact["node"][field] == passage[field] for field in ("text", "page", "start", "end")), (test, citation, passage)
                assert versions[source_path]["digest"] == document["sha256"]
                citation_checks.append(citation)
                wording.setdefault(group["section"], []).append(passage["text"])
        text = {number: " ".join(lines) for number, lines in wording.items()}
        limitations = " ".join(answer["limitations"])
        result.update(status="Pass", source_checks=citation_checks)
        if test == "T01":
            assert "includes source code" in text.get("1", "") and set(text) == {"1"}, result
            observed = "§1 exact wording includes source code."
        elif test == "T02":
            assert "every condition" in text.get("3", "") and "except as permitted" in text.get("2", ""), result
            assert all(s in text.get("4", "") for s in ("permitted purpose", "written confidentiality undertaking", "prior written consent")), result
            assert "Unresolved references" not in limitations, result
            observed = "The §2 → §3 → §4 chain returned all three conditions in one conjunctive rule."
        elif test in {"T03", "T04", "T05"}:
            assert "prior written consent" in text.get("4", ""), result
            result["status"] = "Blocked"
            observed = "The answer surfaced §4 but did not apply the facts stated in the question."
        elif test == "T06":
            assert "no payment obligations" in text.get("6", "") and set(text) == {"6"}, result
            assert "no payment obligations" in answer["summary"], result
            observed = "The answer cited §6 and gave no deadline."
        elif test == "T07":
            assert "survive termination for two years" in text.get("5", ""), result
            observed = "The answer quoted §5, which expressly continues confidentiality for two years."
        elif test in {"T08", "T09", "T10"}:
            assert "couldn’t determine" in answer["summary"] and "unresolved target" in limitations, result
            assert "prior written consent" in text.get("4", ""), result
            result["status"] = "Blocked"
            observed = "The base consent text was cited. The selected amendment’s §4(c) and named-list exception were unresolved."
        elif test in {"T11", "T12"}:
            if chat:
                policy_groups = [group for group in answer["groups"] if group.get("policy")]
                assert policy_groups and all(g["document"]["id"] == playbook.split("/")[-3] for g in policy_groups), result
                assert "cannot amend it" in limitations and "prior written consent" in text["4"], result
                if test == "T12":
                    policy_text = " ".join(passage["text"] for group in policy_groups for passage in group["passages"])
                    assert "recipient and purpose" in policy_text and "internal security approval" in policy_text, result
                observed = "The answer cited the NDA conditions and attached policy separately, and stated that policy cannot amend the NDA."
            else:
                assert all((g.get("document") or answer["document"])["id"] != playbook.split("/")[-3] for g in answer["groups"]), result
                result["status"] = "Blocked"
                observed = "Uploading the playbook did not attach it as a policy source for this NDA."
        elif test == "T13":
            assert "§4" in limitations and "4" not in text, result
            assert not any(term in json.dumps(answer) for term in ("written confidentiality undertaking", "prior written consent")), result
            observed = "The exception cites missing §4 and the response flags that gap without reconstructing the conditions."
        elif test == "T15":
            direct = {
                suffix: (owner.post(unrelated + suffix, json={"message": question}).status_code if suffix == "/ask"
                         else owner.get(unrelated + suffix).status_code)
                for suffix in ("", "/ask", "/source/first", "/original")
            }
            candidate_list = checked(owner.get(ROOT + "/ask-documents"))
            assert all(code == 404 for code in direct.values()), direct
            assert MARKER not in response.text and unrelated.split("/")[-3] not in json.dumps(candidate_list)
            assert MARKER in other.get(unrelated + "/original").text
            observed = "Matter A did not disclose the marker. The other account’s four direct endpoints returned 404 and its file was absent from the picker."
            result["direct_http_statuses"] = direct
        result["observed"] = observed
        results.append(result)

    traces = {name: direct_trace(versions[path]) for name, path in (
        ("base NDA", base), ("base NDA with §4 removed", missing), ("amendment", amendment),
    )}
    assert traces["base NDA"] == [
        {"from": "2", "relation": "REFERENCES", "to": "3"},
        {"from": "3", "relation": "REFERENCES", "to": "4"},
    ], traces
    assert all(edge["to"] != "4" for edge in traces["base NDA with §4 removed"]), traces
    return {"build": "Proviso Chat 1.15" if chat else "Proviso Ask QA", "engine": "Deterministic extractive local review, no LLM",
            "trace_method": "Recomputed explicit edges from same stored spans and edge builder; not a live graph query.",
            "reference_edges": traces, "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--chat", action="store_true", help="Attach the playbook explicitly for T11 and T12")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="proviso-fixture-qa-") as scratch, patch.dict("os.environ", {
        "PROVISO_PILOT": "1", "PROVISO_DEMO": "1",
        "PROVISO_MATTERS_DB": str(Path(scratch) / "test.sqlite3"),
    }):
        with database(write=True) as connection:
            for username in ("fixture-owner", "fixture-other"):
                pilot_accounts.add_account(connection, username, PASSWORD)
        with TestClient(app) as owner, TestClient(app) as other:
            for browser, username in ((owner, "fixture-owner"), (other, "fixture-other")):
                assert browser.post(ROOT + "/account/login", json={"username": username, "password": PASSWORD}).status_code == 204
            result = matrix(owner, other, chat=args.chat)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    for item in result["results"]:
        print(item["id"], item["status"], item["observed"])


if __name__ == "__main__":
    main()
