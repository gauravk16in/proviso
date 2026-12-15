"""Exercise editable policy, backward compatibility and exact citation replay."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from .smoke_what_if import FACTS, change, import_receipt, is_evaluation, workspace

FALLBACK = "Draft an internal redacted summary for review."
ESCALATION = "Route the source-code draft to the legal reviewer."
SOURCE_RULE = "When the material includes source code"


def launch(page, url):
    page.goto(url + "/?view=what-if")
    expect(page.get_by_role("heading", name="More facts needed")).to_be_visible()
    expect(page.locator("#receipt-export")).to_be_enabled()


def open_editor(page, keyboard=False):
    button = page.get_by_role("button", name="Edit playbook")
    if keyboard:
        button.focus()
        button.press("Enter")
    else:
        button.click()
    dialog = page.get_by_role("dialog", name="Edit NDA playbook")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Save playbook")).to_be_enabled()
    if keyboard:
        expect(dialog.get_by_label("Team response").first).to_be_focused()
        page.keyboard.press("Tab")
        expect(dialog.get_by_label("Guidance").first).to_be_focused()
    return dialog


def save(dialog, page, keyboard=False):
    button = dialog.get_by_role("button", name="Save playbook")
    with page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/api/playbook")) as save_result:
        with page.expect_response(is_evaluation) as after_edit:
            if keyboard:
                button.focus()
                button.press("Enter")
            else:
                button.click()
    assert save_result.value.ok, save_result.value.text()
    assert after_edit.value.ok, after_edit.value.text()
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("button", name="Edit playbook")).to_be_focused()
    expect(page.locator("#receipt-export")).to_be_enabled()
    return after_edit.value.json()["receipt"]


def verify_design(page, url, keyboard=False):
    launch(page, url)
    for field in FACTS:
        original = change(page, field, "true")["receipt"]
    assert original["result"]["status"] == "met"
    assert original["team_policy"]["snapshot"]["revision"] == 1

    dialog = open_editor(page, keyboard)
    group = dialog.get_by_role("group", name=SOURCE_RULE)
    if keyboard:
        # Check invalid input on the actual form before making a valid edit.
        group.get_by_label("Guidance").fill("")
        dialog.get_by_role("button", name="Save playbook").click()
        expect(dialog).to_be_visible()
        assert not group.get_by_label("Guidance").evaluate("(element) => element.validity.valid")
    group.get_by_label("Team response").select_option("fallback")
    group.get_by_label("Guidance").fill(FALLBACK)
    fallback_result = save(dialog, page, keyboard)
    assert fallback_result["team_policy"]["snapshot"]["revision"] == 2
    assert fallback_result["result"] == original["result"]
    expect(page.locator("#policy-result")).to_contain_text(FALLBACK)
    expect(page.locator("#what-if-summary")).to_contain_text("Cited conditions met")

    with page.expect_download() as download:
        page.get_by_role("button", name="Export receipt").click()
    receipt = json.loads(download.value.path().read_text())
    assert receipt == fallback_result

    dialog = open_editor(page, keyboard)
    group = dialog.get_by_role("group", name=SOURCE_RULE)
    group.get_by_label("Team response").select_option("escalation")
    group.get_by_label("Guidance").fill(ESCALATION)
    newer = save(dialog, page)
    assert newer["team_policy"]["snapshot"]["revision"] == 3
    assert newer["result"] == original["result"]
    expect(page.locator("#policy-result")).to_contain_text(ESCALATION)
    expect(page.locator("#policy-result")).not_to_contain_text(FALLBACK)

    blocked = change(page, "prior-written-consent", "false")
    assert blocked["receipt"]["result"]["status"] == "blocked"
    expect(page.locator("#policy-result")).to_contain_text(ESCALATION)
    replay = import_receipt(page, receipt)
    assert replay.ok and replay.json()["receipt"] == receipt, replay.text()
    expect(page.get_by_label("The discloser gave prior written consent")).to_have_value("true")
    expect(page.locator("#policy-result")).to_contain_text("Receipt revision 2")
    expect(page.locator("#policy-result")).to_contain_text(FALLBACK)
    expect(page.locator("#policy-result")).not_to_contain_text(ESCALATION)

    citation = page.get_by_role("button", name="Open exact consent wording")
    if keyboard:
        citation.focus()
        citation.press("Enter")
    else:
        citation.click()
    expect(page.locator(".span-row.focused mark")).to_have_text("unless the Discloser gives prior written consent.")
    if keyboard:
        page.keyboard.press("Escape")
    else:
        page.get_by_role("button", name="Back to review").click()
    expect(citation).to_be_focused()

    legacy_path = Path("examples/illustrative-disclosure.receipt.json")
    legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
    replay = import_receipt(page, legacy)
    assert replay.ok and replay.json()["receipt"] == legacy, replay.text()
    expect(page.locator("#policy-result")).to_have_text("Contract-only receipt")

    if keyboard:
        dialog = open_editor(page)
        for option in dialog.get_by_label("Team response").all():
            option.select_option("off")
        empty = save(dialog, page)
        assert empty["team_policy"]["snapshot"]["revision"] == 4
        assert not empty["team_policy"]["findings"]
        expect(page.locator("#policy-result")).to_contain_text("All team preferences are off.")

    assert page.locator("body").evaluate("(body) => body.scrollWidth <= window.innerWidth")
    width = page.viewport_size["width"]
    print(f"{width}px: policy-only change, exact source and prior revision replay verified", flush=True)
    return receipt


def verify_storage(page, url, receipt):
    launch(page, url)
    expect(page.locator("#policy-result")).to_contain_text("Playbook revision 4")
    expect(page.locator("#policy-result")).to_contain_text("All team preferences are off.")
    replay = import_receipt(page, receipt)
    assert replay.ok and replay.json()["receipt"] == receipt, replay.text()
    expect(page.locator("#policy-result")).to_contain_text(FALLBACK)

    # Stale edits and invalid enabled preferences leave the stored revision intact.
    current = page.request.get(url + "/api/playbook").json()["snapshot"]
    edit = {"base_revision": current["revision"], "base_snapshot_id": current["snapshot_id"], "rules": current["rules"]}
    invalid = {**edit, "rules": {**edit["rules"], "disclosure": {"action": "requirement", "guidance": "  "}}}
    assert page.request.put(url + "/api/playbook", data=invalid).status == 422
    assert page.request.put(url + "/api/playbook", data={**edit, "base_revision": 2}).status == 409
    assert page.request.get(url + "/api/playbook").json()["snapshot"] == current
    print("Local persistence across restarts, empty policy and edit checks verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use the configured local HydraDB")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="proviso-playbook-") as scratch, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        desktop = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        desktop_db = Path(scratch) / "desktop.sqlite3"
        with workspace(args.live, desktop_db) as url:
            receipt = verify_design(desktop, url, keyboard=True)
        if not args.live:
            with workspace(False, desktop_db) as url:
                verify_storage(desktop, url, receipt)
            with workspace(False, Path(scratch) / "mobile.sqlite3") as url:
                phone = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                launch(phone, url)
                missing = import_receipt(phone, receipt)
                assert missing.status == 409
                expect(phone.locator("#what-if-error")).to_contain_text("playbook revision is unavailable")
                verify_design(phone, url)
        browser.close()


if __name__ == "__main__":
    main()
