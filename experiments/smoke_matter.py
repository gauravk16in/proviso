"""Exercise the bundled matter workflows from their browser entry point."""
import argparse
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from .smoke_what_if import workspace


def browser_fixture(page, url):
    page.goto(url + "/?view=matter")
    expect(page.get_by_role("heading", name="Compare NDA revisions")).to_be_visible()
    expect(page.locator("#doc-title")).to_contain_text("Consultant disclosure NDA")


def verify_versions(page, url):
    browser_fixture(page, url)
    data = page.request.get(url + "/api/matter/versions").json()
    assert {change["kind"] for change in data["changes"]} == {"modified", "moved", "added", "removed"}
    assert data["before"]["sha256"] != data["after"]["sha256"]
    for change in data["changes"]:
        for side in ("before", "after"):
            proof = change[side]
            if proof:
                doc = page.request.get(url + "/api/document/" + proof["document"]["id"]).json()
                node = proof["node"]
                assert doc["text"][node["start"]:node["end"]] == node["text"]
    override = page.locator(".matter-change").filter(has_text="Source-code override")
    expect(override.get_by_text("modified", exact=True)).to_be_visible()
    expect(override.get_by_text("separately approves", exact=False)).to_be_visible()
    for side, text in (("After", "separately approves"), ("Before", "unless the Discloser gives prior written consent.")):
        cite = override.get_by_role("button", name=f"Open {side.lower()} source", exact=False)
        cite.focus()
        cite.press("Enter")
        expect(page.locator(".span-row.focused mark")).to_contain_text(text)
        page.keyboard.press("Escape")
        expect(cite).to_be_focused()

    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Check a prior receipt").click()
    legacy_path = Path("examples/illustrative-disclosure.receipt.json")
    with page.expect_response(lambda response: response.url.endswith("/api/matter/version-impact")) as checked:
        chooser.value.set_files(legacy_path)
    assert checked.value.ok, checked.value.text()
    expect(page.get_by_text("Revision 2 needs a separate review")).to_be_visible()
    expect(page.locator("#version-receipt-result")).to_contain_text("project-register approval")
    receipt = json.loads(legacy_path.read_text())
    assert page.request.post(url + "/api/what-if/replay", data=receipt).json()["receipt"] == receipt
    assert page.locator("body").evaluate("(body) => body.scrollWidth <= window.innerWidth")
    print(f"{page.viewport_size['width']}px: moved, modified, added and removed clauses, exact sources and old receipt impact verified",
          flush=True)


def verify_feedback(page, url, saved_note):
    browser_fixture(page, url)
    override = page.locator(".matter-change").filter(has_text="Source-code override")
    override.get_by_role("button", name="Review after passage").click()
    expect(page.get_by_role("heading", name="Reviewer notes")).to_be_visible()
    expect(page.locator("#feedback-exact")).to_contain_text("separately approves")
    expect(page.get_by_role("button", name="Save note")).to_be_disabled()
    exact = page.request.get(url + "/api/matter/feedback/matter:consultant-nda-v2").json()
    excerpt = next(entry for entry in exact["excerpts"] if entry["node"]["text"].startswith("5.1 Notwithstanding"))
    path = url + "/api/matter/feedback/matter:consultant-nda-v2/" + excerpt["node"]["key"]
    payload = {
        "disposition": "correct", "note": saved_note,
        "revision_sha256": exact["document"]["sha256"], "evidence_sha256": excerpt["evidence_sha256"],
    }
    assert page.request.put(path, data=payload).status == 403
    page.get_by_label("Save reviewer notes on this device").check()
    expect(page.get_by_role("button", name="Save note")).to_be_enabled()
    page.get_by_label("Reviewer disposition").select_option("correct")
    page.get_by_label("Reviewer note", exact=True).fill(saved_note)
    page.get_by_role("button", name="Save note").click()
    expect(page.locator("#feedback-saved")).to_contain_text(saved_note)
    expect(page.locator("#feedback-saved")).to_contain_text("Correction suggested")
    assert page.request.put(path, data={**payload, "revision_sha256": "0" * 64}).status == 409

    cite = page.get_by_role("button", name="Open exact clause source", exact=False)
    cite.focus()
    cite.press("Enter")
    expect(page.locator(".span-row.focused mark")).to_contain_text("separately approves")
    expect(page.locator(".span-row.focused mark")).not_to_contain_text(saved_note)
    page.keyboard.press("Escape")
    expect(cite).to_be_focused()

    page.get_by_label("Document revision").select_option("demo:consultant-nda")
    expect(page.locator("#feedback-saved")).to_contain_text("No notes for this revision.")
    expect(page.locator("#feedback-saved")).not_to_contain_text(saved_note)
    page.get_by_label("Document revision").select_option("matter:consultant-nda-v2")
    expect(page.locator("#feedback-saved")).to_contain_text(saved_note)
    page.get_by_label("Save reviewer notes on this device").uncheck()
    expect(page.get_by_role("button", name="Save note")).to_be_disabled()
    assert page.request.put(path, data=payload).status == 403
    print(f"{page.viewport_size['width']}px: opt-in, on-source correction, revision isolation and opt-out verified", flush=True)


def verify_feedback_restart(page, url, saved_note):
    page.goto(url + "/?view=matter&tool=feedback")
    page.get_by_label("Document revision").select_option("matter:consultant-nda-v2")
    expect(page.locator("#feedback-saved")).to_contain_text(saved_note)
    expect(page.get_by_label("Save reviewer notes on this device")).not_to_be_checked()
    page.get_by_role("button", name="Reopen reviewed passage").click()
    page.get_by_role("button", name="Remove note").click()
    expect(page.locator("#feedback-saved")).to_contain_text("No notes for this revision.")
    page.get_by_label("Save reviewer notes on this device").check()
    expect(page.get_by_role("button", name="Save note")).to_be_enabled()
    page.get_by_label("Reviewer disposition").select_option("accept")
    page.get_by_role("button", name="Save note").click()
    expect(page.locator("#feedback-saved")).to_contain_text("Accepted")
    page.get_by_label("Reviewer disposition").select_option("reject")
    page.get_by_label("Reviewer note", exact=True).fill("The selected clause does not support that interpretation.")
    page.get_by_role("button", name="Save note").click()
    expect(page.locator("#feedback-saved")).to_contain_text("Rejected")
    print("Local notes persist across restarts; accept, correct, reject and remove verified", flush=True)


DELETION = "matter:atlas-deletion"
EXTENDED = "matter:atlas-extended-deletion"
RETENTION = "matter:atlas-archive"


def choose_schedules(page, url, deletion=DELETION):
    page.goto(url + "/?view=matter&tool=conflict")
    expect(page.get_by_role("heading", name="Deletion and retention")).to_be_visible()
    page.get_by_label("Deletion schedule", exact=True).select_option(deletion)
    page.get_by_label("Retention schedule", exact=True).select_option(RETENTION)


def confirm_conflict_facts(page):
    page.locator("#conflict-same-party").select_option("true")
    page.locator("#conflict-same-records").select_option("true")
    page.locator("#conflict-written-hold").select_option("false")
    page.get_by_label("Common termination date").fill("2027-01-01")
    page.get_by_label("Planned deletion date (optional)").fill("2027-01-15")


def compare(page):
    with page.expect_response(lambda response: response.url.endswith("/api/matter/conflicts")) as observed:
        page.get_by_role("button", name="Compare schedules").click()
    assert observed.value.ok, observed.value.text()
    return observed.value.json()


def verify_conflict(page, url, live):
    choose_schedules(page, url)
    unknown = compare(page)
    expect(page.get_by_role("heading", name="Possible conflict")).to_be_visible()
    assert len(unknown["missing"]) == 4
    question = page.get_by_role("button", name="What termination date applies under both schedules?")
    question.click()
    expect(page.get_by_label("Common termination date")).to_be_focused()

    confirm_conflict_facts(page)
    expect(page.locator("#conflict-summary")).to_be_empty()
    conflict = compare(page)
    expect(page.get_by_role("heading", name="Evidenced incompatibility")).to_be_visible()
    expect(page.locator("#conflict-summary")).to_contain_text("2027-01-31")
    expect(page.locator("#conflict-summary")).to_contain_text("2028-01-01")
    graph = "Live HydraDB via SelfGraph" if live else "Illustrative in-memory graph"
    for schedule in conflict["schedules"]:
        assert schedule["graph_source"] == graph
        assert {dep["relationship"] for dep in schedule["dependencies"]} == {"SUBJECT_TO", "EXCEPTION_REF"}
        for evidence in [schedule["obligation"], *(dep["evidence"] for dep in schedule["dependencies"])]:
            document = page.request.get(url + "/api/document/" + evidence["document"]["id"]).json()
            node = evidence["node"]
            assert document["text"][node["start"]:node["end"]] == node["text"]

    retention_card = page.locator(".conflict-source").filter(has_text="Atlas archive retention schedule")
    retention_card.locator("summary").click()
    cite = retention_card.get_by_role("button", name="Open exception clause source", exact=False)
    cite.focus()
    cite.press("Enter")
    expect(page.locator(".span-row.focused mark")).to_contain_text("never delivered")
    page.keyboard.press("Escape")
    expect(cite).to_be_focused()

    page.locator("#conflict-written-hold").select_option("true")
    hold = compare(page)
    assert hold["status"] == "no_conflict"
    expect(page.locator("#conflict-summary")).to_contain_text("written-instruction exception")

    page.locator("#conflict-written-hold").select_option("false")
    page.get_by_label("Deletion schedule", exact=True).select_option(EXTENDED)
    compatible = compare(page)
    assert compatible["status"] == "no_conflict"
    expect(page.get_by_role("heading", name="No conflict")).to_be_visible()
    expect(page.locator("#conflict-summary")).to_contain_text("modeled deletion window")

    for field in ("same_party", "same_records"):
        inputs = {"deletion_document": DELETION, "retention_document": RETENTION, "same_party": "true",
                  "same_records": "true", "written_hold": "false", "termination_on": "2027-01-01"}
        inputs[field] = "false"
        check = page.request.post(url + "/api/matter/conflicts", data=inputs)
        assert check.ok and check.json()["status"] == "no_conflict", check.text()
    assert page.locator("body").evaluate("(body) => body.scrollWidth <= window.innerWidth")
    print(f"{page.viewport_size['width']}px: applicability, exact typed dependencies and all three conflict outcomes verified ({graph})",
          flush=True)


def capture(browser, url, target):
    target.mkdir(parents=True, exist_ok=True)
    desktop = browser.new_page(viewport={"width": 1440, "height": 1100}, reduced_motion="reduce")
    choose_schedules(desktop, url)
    confirm_conflict_facts(desktop)
    compare(desktop)
    panel = desktop.locator(".conflict-source").filter(has_text="Atlas archive retention schedule")
    panel.get_by_role("button", name="Open obligation source", exact=False).click()
    expect(desktop.locator(".span-row.focused mark")).to_contain_text("365")
    desktop.locator("#conflict-summary").evaluate("(element) => element.scrollIntoView({block: 'center'})")
    desktop.screenshot(path=target / "Proviso-Matter-Desktop.png", animations="disabled")
    desktop.close()

    phone = browser.new_page(viewport={"width": 390, "height": 1040}, is_mobile=True, has_touch=True, reduced_motion="reduce")
    browser_fixture(phone, url)
    phone.locator("#version-changes").evaluate("(element) => element.scrollIntoView({block: 'start'})")
    phone.screenshot(path=target / "Proviso-Matter-Mobile.png", animations="disabled")
    phone.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="proviso-matter-test-") as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        desktop = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        note = "Confirm the register approval against the matter file."
        desktop_db = Path(temp) / "desktop-feedback.sqlite3"
        with workspace(args.live, feedback_db=desktop_db) as url:
            verify_versions(desktop, url)
            verify_feedback(desktop, url, note)
            verify_conflict(desktop, url, args.live)
        if not args.live:
            with workspace(False, feedback_db=desktop_db) as url:
                verify_feedback_restart(desktop, url, note)
            with workspace(False) as url:
                phone = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                verify_versions(phone, url)
                verify_feedback(phone, url, note)
                verify_conflict(phone, url, False)
                if args.screenshots:
                    capture(browser, url, args.screenshots)
        browser.close()


if __name__ == "__main__":
    main()
