"""Exercise amendment selection and exact citations in the real Ask interface."""
import argparse
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from .smoke_uploaded_ask import ask, check_source
from .smoke_what_if import workspace

RULE = "2. The recipient shall not disclose Confidential Information except to advisers with a need to know."
AMENDMENT = ("Section 2 is replaced as follows: The recipient may disclose source code to an adviser "
             "only if the discloser gives prior written consent.")
QUESTION = "Can I disclose source code to an adviser?"


def upload(page, base, matter, name, content):
    response = page.request.post(
        f"{base}/api/private/matters/{matter}/documents",
        params={"name": name}, data=content, headers={"Content-Type": "application/octet-stream"},
    )
    assert response.ok, response.text()
    return response.json()


def select(page, name, review_on=""):
    page.get_by_role("button", name=re.compile("Compare amendment|Amendment selected")).press("Enter")
    page.get_by_label("Amendment revision").select_option(label=f"{name} · r1")
    page.get_by_label("Review date (optional)").fill(review_on)
    page.get_by_role("button", name="Start comparison").press("Enter")
    expect(page.get_by_role("button", name="Amendment selected")).to_be_visible()


def walkthrough(browser, base, viewport, screenshots):
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/?view=contracts")
    expect(page.get_by_role("button", name="Create matter")).to_be_enabled()
    matter = page.request.post(base + "/api/private/matters", data={"name": "Supplier matter"}).json()["id"]

    pdf_page = context.new_page()
    pdf_page.set_content(f"<p>{RULE}</p><p>9. Notices must be sent by post.</p>")
    nda = upload(page, base, matter, "Supplier NDA.pdf", pdf_page.pdf())
    pdf_page.set_content(
        '<p>This amendment takes effect on January 15, 2027.</p>'
        f'<p style="break-before: page">{AMENDMENT}</p>'
    )
    upload(page, base, matter, "Source code amendment.pdf", pdf_page.pdf())
    pdf_page.close()
    upload(page, base, matter, "Notices.txt", b"Section 9 is replaced as follows: Notices may be sent by email.")
    upload(page, base, matter, "Negotiation.txt", b"The parties will revisit disclosure permissions for source code and advisers.")
    page.goto(f"{base}/?view=contracts&matter={matter}&document={nda['document_id']}&revision=1")
    page.get_by_role("link", name="Ask about this revision").click()
    select(page, "Source code amendment.pdf", "2027-01-14")
    expect(ask(page, QUESTION)).to_contain_text("review the original wording")

    select(page, "Source code amendment.pdf", "2027-01-15")
    expect(ask(page, QUESTION)).to_contain_text("read the amended wording")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    check_source(page, re.compile("Original wording.*§2"), RULE, 1)
    citation = page.locator("[data-current] [data-answer]").get_by_role("button", name=re.compile("Amendment replaces.*§2"))
    expect(citation).to_have_count(1)
    citation.press("Enter")
    reader = page.get_by_role("dialog")
    expect(reader).to_have_accessible_name("Source code amendment.pdf")
    expect(reader.locator("#ask-source-meta")).to_contain_text("Page 2 · Revision 1")
    highlights = reader.locator("mark")
    expect(highlights.first).to_be_visible()
    assert " ".join(" ".join(highlights.all_text_contents()).split()) == AMENDMENT
    if screenshots:
        page.screenshot(path=screenshots / f"amendment-ask-{viewport['width']}.png", animations="disabled")
    page.keyboard.press("Escape")
    expect(citation).to_be_focused()

    page.reload()
    expect(page.get_by_role("button", name="Amendment selected")).to_be_visible()
    expect(ask(page, QUESTION)).to_contain_text("read the amended wording")
    compare_url = page.url

    select(page, "Notices.txt")
    expect(ask(page, QUESTION)).to_contain_text("changes other identified sections")
    select(page, "Negotiation.txt")
    answer = ask(page, QUESTION)
    expect(answer).to_contain_text("couldn’t determine")
    expect(answer).to_contain_text("revisit disclosure permissions")

    other = browser.new_page(viewport=viewport)
    other.goto(compare_url)
    expect(other.get_by_text("This document revision is unavailable in this browser.", exact=False)).to_be_visible()
    other.context.close()
    assert not errors, errors
    context.close()
    print(f"{viewport['width']}px: timed replacement, exact pages in both files, unrelated and ambiguous amendments verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="proviso-amendment-ask-") as scratch:
        os.environ["PROVISO_MATTERS_DB"] = str(Path(scratch) / "matters.sqlite3")
        with workspace(False) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            for width, height in ((1440, 1000), (390, 900)):
                walkthrough(browser, base, {"width": width, "height": height}, args.screenshots)
            browser.close()


if __name__ == "__main__":
    main()
