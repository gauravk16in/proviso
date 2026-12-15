"""Review an uploaded NDA through the actual Proviso Ask interface."""
import argparse
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from .smoke_what_if import workspace

RULE = "2. The recipient shall not disclose Confidential Information except as allowed by Section 7."
EXCEPTION = "7. The recipient may disclose information to an adviser with a need to know, subject to Clause 8."
QUESTION = "Can I share this with my adviser?"
FIXTURE_NDA = Path(__file__).resolve().parents[1] / "verification/ask-qa/fixtures/A-base-nda.txt"


def ask(page, question):
    composer = page.locator("[data-current] [data-composer] textarea")
    composer.fill(question)
    composer.press("Enter")
    answer = page.locator("[data-current] [data-answer]")
    expect(answer).to_be_visible()
    return answer


def check_source(page, label, wording, number, keep_open=False):
    source = page.locator("[data-current] [data-answer]").get_by_role("button", name=label)
    source.focus()
    source.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog.locator("mark")).to_have_text(wording)
    expect(dialog.locator("#ask-source-meta")).to_contain_text(f"Page {number} · Revision 1")
    if not keep_open:
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(source).to_be_focused()


def walkthrough(browser, base, viewport, screenshots):
    context = browser.new_context(viewport=viewport)
    pdf_page = context.new_page()
    pdf_page.set_content(
        f'<p>{RULE}</p><p style="break-before: page">{EXCEPTION}</p>'
    )
    pdf = pdf_page.pdf()
    pdf_page.close()

    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/?view=contracts")
    page.get_by_label("Matter name").fill("Vendor review")
    page.get_by_role("button", name="Create matter").press("Enter")
    expect(page.get_by_role("heading", name="Vendor review")).to_be_visible()
    page.get_by_label("Contract file").set_input_files({
        "name": "Supplier NDA.pdf", "mimeType": "application/pdf", "buffer": pdf,
    })
    with page.expect_response(lambda response: response.request.method == "POST" and "/documents?" in response.url) as upload:
        page.get_by_role("button", name="Upload document").press("Enter")
    assert upload.value.ok, upload.value.text()
    expect(page.get_by_role("heading", name="Supplier NDA.pdf · Revision 1")).to_be_visible()
    page.get_by_role("link", name="Ask about this revision").click()
    expect(page.get_by_text("Vendor review · Private matter")).to_be_visible()
    expect(page.locator("#ask-thread-case")).to_have_text("Revision 1")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    uploaded_ask_url = page.url

    answer = ask(page, QUESTION)
    expect(answer).to_contain_text(RULE)
    expect(answer).to_contain_text(EXCEPTION)
    expect(answer).to_contain_text("§8")
    check_source(page, re.compile("Governing wording.*§2"), RULE, 1)
    check_source(page, re.compile("Condition or exception.*§7"), EXCEPTION, 2, keep_open=True)
    if screenshots:
        page.screenshot(path=screenshots / f"uploaded-nda-citation-{viewport['width']}.png", animations="disabled")
    page.keyboard.press("Escape")

    expect(ask(page, "Which exceptions apply?")).to_contain_text(EXCEPTION)
    expect(ask(page, "Should I sign this agreement?")).to_contain_text("name a clause number")
    page.reload()
    expect(ask(page, "What does Section 7 say?")).to_contain_text(EXCEPTION)

    other = browser.new_page(viewport=viewport)
    other.goto(uploaded_ask_url)
    expect(other.get_by_text("This document revision is unavailable in this browser.", exact=False)).to_be_visible()
    expect(other.locator("[data-composer] textarea")).to_have_count(0)
    other.context.close()

    page.goto(base)
    page.get_by_label("Matter", exact=True).select_option(label="Supplier NDA.pdf · r1")
    expect(ask(page, QUESTION)).to_contain_text(EXCEPTION)
    assert not errors, errors
    context.close()
    print(f"{viewport['width']}px: uploaded rule, page-two exception, missing reference, follow-up and access verified", flush=True)


def verify_numbered_fixture(browser, base, viewport):
    page = browser.new_page(viewport=viewport)
    page.goto(base + "/?view=contracts")
    page.get_by_label("Matter name").fill("Synthetic consultant NDA")
    page.get_by_role("button", name="Create matter").press("Enter")
    expect(page.get_by_role("heading", name="Synthetic consultant NDA")).to_be_visible()
    page.get_by_label("Contract file").set_input_files(FIXTURE_NDA)
    with page.expect_response(lambda response: response.request.method == "POST" and "/documents?" in response.url) as uploaded:
        page.get_by_role("button", name="Upload document").press("Enter")
    assert uploaded.value.ok, uploaded.value.text()
    page.get_by_role("link", name="Ask about this revision").click()
    with page.expect_response(lambda response: response.url.endswith("/versions/1/ask")) as reviewed:
        answer = ask(page, "Can we share with a consultant?")
    groups = reviewed.value.json()["groups"]
    assert [group["section"] for group in groups] == ["2", "3", "4"]
    expect(answer.locator("[data-cite]")).to_have_count(3)
    for group in groups:
        citation = answer.get_by_role("button", name=re.compile(rf"§{group['section']}$"))
        verify_grouped_source(page, citation, group["passages"])
    page.context.close()
    print(f"{viewport['width']}px: exact highlights verified for the synthetic NDA’s rule, permission, and three conditions", flush=True)


def verify_grouped_source(page, citation, passages):
    citation.focus()
    citation.press("Enter")
    dialog = page.get_by_role("dialog")
    marks = dialog.locator("mark")
    expect(marks).to_have_count(len(passages))
    assert marks.all_text_contents() == [passage["text"] for passage in passages]
    expect(dialog.locator("#ask-source-meta")).to_contain_text("Revision 1")
    page.keyboard.press("Escape")
    expect(citation).to_be_focused()


def verify_public_pdf(browser, base, viewport, pdf):
    page = browser.new_page(viewport=viewport)
    page.goto(base + "/?view=contracts")
    page.get_by_label("Matter name").fill("Public NDA template")
    page.get_by_role("button", name="Create matter").press("Enter")
    expect(page.get_by_role("heading", name="Public NDA template")).to_be_visible()
    page.get_by_label("Contract file").set_input_files(pdf)
    with page.expect_response(lambda response: response.request.method == "POST" and "/documents?" in response.url) as uploaded:
        page.get_by_role("button", name="Upload document").press("Enter")
    assert uploaded.value.ok, uploaded.value.text()
    page.get_by_role("link", name="Ask about this revision").click()
    question = "Can we share confidential information with an external contractor without prior written approval? What conditions apply?"
    with page.expect_response(lambda response: response.url.endswith("/versions/1/ask")) as reviewed:
        answer = ask(page, question)
    groups = reviewed.value.json()["groups"]
    assert [group["section"] for group in groups] == ["2"], groups
    expect(answer).to_contain_text("remains responsible for their compliance")
    citation = answer.locator("[data-cite]")
    expect(citation).to_have_count(1)
    verify_grouped_source(page, citation, groups[0]["passages"])
    with page.expect_response(lambda response: response.url.endswith("/versions/1/ask")) as reviewed:
        ask(page, "What does Section 4 say?")
    assert any(group["section"] == "4" for group in reviewed.value.json()["groups"])
    page.context.close()
    print(f"{viewport['width']}px: Common Paper PDF retains the end of §2 and opens the full clause in one citation", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--common-paper-pdf", type=Path, help="Optional official combined cover page and terms PDF")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="proviso-nda-ask-") as scratch:
        os.environ["PROVISO_MATTERS_DB"] = str(Path(scratch) / "matters.sqlite3")
        with workspace(False) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            for width, height in ((1440, 1000), (390, 900)):
                viewport = {"width": width, "height": height}
                walkthrough(browser, base, viewport, args.screenshots)
                verify_numbered_fixture(browser, base, viewport)
                if args.common_paper_pdf:
                    verify_public_pdf(browser, base, viewport, args.common_paper_pdf)
            browser.close()


if __name__ == "__main__":
    main()
