"""Simulate a supervised pilot with a matter owner, reviewer and outsider."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from experiments.smoke_amendment_ask import AMENDMENT, RULE, QUESTION, select
from experiments.smoke_review_reports import SECOND
from experiments.smoke_uploaded_ask import ask
from experiments.smoke_what_if import workspace
from proviso_app import server, pilot_accounts
from proviso_app.private_matters import database

PASSWORD = "pilot fixture for browser checks"


def login(page, url, username):
    page.goto(url + "/?view=contracts")
    page.get_by_label("Pilot username", exact=True).fill(username)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).press("Enter")
    expect(page.get_by_text(f"Signed in as {username}", exact=True)).to_be_visible()


def upload_document(page, name, original):
    page.get_by_label("Contract file").set_input_files({"name": name, "mimeType": "application/pdf", "buffer": original})
    with page.expect_response(lambda r: r.request.method == "POST" and "/documents?" in r.url) as uploaded:
        page.get_by_role("button", name="Upload document").press("Enter")
    assert uploaded.value.ok, uploaded.value.text()
    expect(page.get_by_role("heading", name=name + " · Revision 1")).to_be_visible()
    return parse_qs(urlsplit(page.url).query)["document"][0]


def exercise(browser, url, viewport, output):
    clock = perf_counter()
    owner = browser.new_context(viewport=viewport).new_page()
    reviewer = browser.new_context(viewport=viewport).new_page()
    outsider = browser.new_context(viewport=viewport).new_page()
    errors = []
    for tab in (owner, reviewer, outsider):
        tab.on("pageerror", lambda error: errors.append(str(error)))
    login(owner, url, "pilot-owner")
    login(reviewer, url, "pilot-reviewer")
    login(outsider, url, "pilot-outsider")
    owner.get_by_label("Matter name").fill("Simulated supplier review")
    owner.get_by_role("button", name="Create matter").press("Enter")
    expect(owner.get_by_role("heading", name="Simulated supplier review")).to_be_visible()
    matter_url = owner.url

    editor = owner.context.new_page()
    editor.set_content(f"<p>{RULE}</p>")
    nda = editor.pdf()
    editor.set_content('<p>This amendment takes effect on January 15, 2027.</p>'
                       f'<p style="break-before: page">{AMENDMENT}</p>')
    amendment = editor.pdf()
    editor.close()
    nda_document = upload_document(owner, "Pilot NDA.pdf", nda)
    upload_document(owner, "Pilot amendment.pdf", amendment)
    owner.get_by_label("Reviewer's pilot username").fill("pilot-reviewer")
    owner.get_by_role("button", name="Grant reviewer access").press("Enter")
    expect(owner.get_by_text("Reviewer access granted.", exact=True)).to_be_visible()

    nda_url = matter_url + "&document=" + nda_document + "&revision=1"
    outsider.goto(nda_url)
    expect(outsider.get_by_text("Matter not found.", exact=True)).to_be_visible()
    reviewer.goto(nda_url)
    expect(reviewer.get_by_role("button", name="Upload document")).to_be_hidden()
    expect(reviewer.get_by_role("button", name="Delete document")).to_be_hidden()
    reviewer.get_by_role("link", name="Ask about this revision").click()
    select(reviewer, "Pilot amendment.pdf", "2027-01-15")
    expect(ask(reviewer, QUESTION)).to_contain_text("read the amended wording")
    panel = reviewer.get_by_role("region", name="Review and export")
    panel.get_by_role("button", name="Review findings").press("Enter")
    panel.get_by_label("Finding", exact=True).select_option(label="Amendment replaces §2")
    panel.get_by_label("Reviewer note").fill(SECOND)
    panel.get_by_role("button", name="Save decision").press("Enter")
    expect(panel.get_by_text("Corrected · Revision 1 · pilot-reviewer", exact=True)).to_be_visible()
    with reviewer.expect_download() as download:
        panel.get_by_role("button", name="Export report").press("Enter")
    html = download.value.path().read_text()
    assert "pilot-reviewer" in html and "Open exact source in Proviso" in html and "Page 2" in html
    with TemporaryDirectory(prefix="proviso-pilot-export-") as scratch:
        report_path = Path(scratch) / download.value.suggested_filename
        download.value.save_as(report_path)
        report = reviewer.context.new_page()
        report.goto(report_path.as_uri())
        report.locator('article[id^="source-"]').filter(has_text="may disclose source code").get_by_role(
            "link", name="Open exact source in Proviso",
        ).click()
        expect(report.get_by_role("dialog").locator("mark")).to_contain_text("Section 2 is replaced")
        expect(report.locator("#contract-source-meta")).to_contain_text("Page 2 · Revision 1")
        report.close()
    if output:
        panel.scroll_into_view_if_needed()
        reviewer.screenshot(path=output / f"pilot-review-{viewport['width']}.png", animations="disabled")
    saved_href = panel.get_by_role("link", name="Open saved review").get_attribute("href")

    owner.goto(matter_url)
    owner.get_by_role("button", name="Revoke access for pilot-reviewer").press("Enter")
    expect(owner.get_by_text("Access revoked.", exact=True)).to_be_visible()
    reviewer.goto(url + saved_href)
    expect(reviewer.get_by_text("Matter not found.", exact=True)).to_be_visible()
    owner.get_by_role("link", name="Pilot amendment.pdf · Revision 1").click()
    owner.get_by_role("button", name="Delete document", exact=True).press("Enter")
    owner.get_by_role("button", name="Delete all revisions").press("Enter")
    expect(owner.get_by_role("link", name="Pilot amendment.pdf · Revision 1")).to_have_count(0)
    expect(owner.get_by_role("heading", name="Saved reviews")).to_be_hidden()
    assert not errors, errors
    for tab in (outsider, reviewer, owner):
        tab.context.close()
    return {"width": viewport["width"], "browser_workflow_seconds": round(perf_counter()-clock, 2),
            "uploads": 2, "corrections": 1, "exports": 1, "isolation_checks": 2,
            "dependent_review_removed": True, "human_participants": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        for width, height in ((1440, 1000), (390, 900)):
            with TemporaryDirectory(prefix="proviso-pilot-rehearsal-") as scratch:
                os.environ["PROVISO_MATTERS_DB"] = str(Path(scratch) / "pilot.sqlite3")
                with database(write=True) as connection:
                    for username in ("pilot-owner", "pilot-reviewer", "pilot-outsider"):
                        pilot_accounts.add_account(connection, username, PASSWORD)
                with workspace(False, pilot=True) as url:
                    result = exercise(browser, url, {"width": width, "height": height}, args.output)
                    results.append(result)
                    print(json.dumps(result), flush=True)
        browser.close()
    if args.output:
        (args.output / "pilot_rehearsal.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
