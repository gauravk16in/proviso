"""Verify a reviewer correction and its portable source-linked report."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from .smoke_amendment_ask import AMENDMENT, QUESTION, RULE, select, upload
from .smoke_uploaded_ask import ask
from .smoke_what_if import workspace

FIRST = "Confirm the exact wording before allowing any disclosure."
SECOND = "Record the discloser's written consent for the proposed source-code disclosure."


def walkthrough(browser, base, viewport, screenshots):
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/?view=contracts")
    expect(page.get_by_role("button", name="Create matter")).to_be_enabled()
    matter = page.request.post(base + "/api/private/matters", data={"name": "Supplier review"}).json()["id"]
    pdf_page = context.new_page()
    pdf_page.set_content(f"<p>{RULE}</p>")
    nda = upload(page, base, matter, "Supplier NDA.pdf", pdf_page.pdf())
    pdf_page.set_content(
        '<p>This amendment takes effect on January 15, 2027.</p>'
        f'<p style="break-before: page">{AMENDMENT}</p>'
    )
    upload(page, base, matter, "Source code amendment.pdf", pdf_page.pdf())
    pdf_page.close()
    page.goto(f"{base}/?matter={matter}&document={nda['document_id']}&revision=1")
    select(page, "Source code amendment.pdf", "2027-01-15")
    expect(ask(page, QUESTION)).to_contain_text("read the amended wording")

    panel = page.get_by_role("region", name="Review and export")
    panel.get_by_role("button", name="Review findings").press("Enter")
    expect(panel.get_by_label("Finding", exact=True)).to_be_visible()
    panel.get_by_label("Finding", exact=True).select_option(label="Amendment replaces §2")
    panel.get_by_label("Reviewer note").fill(FIRST)
    panel.get_by_role("button", name="Save decision").press("Enter")
    expect(panel.get_by_text("Corrected · Revision 1", exact=True)).to_be_visible()
    panel.get_by_label("Reviewer note").fill(SECOND)
    panel.get_by_role("button", name="Save decision").press("Enter")
    expect(panel.get_by_text("Corrected · Revision 2", exact=True)).to_be_visible()
    expect(page.locator("[data-current] [data-answer]")).to_contain_text("prior written consent")

    if screenshots:
        panel.scroll_into_view_if_needed()
        page.screenshot(path=screenshots / f"reviewer-correction-{viewport['width']}.png", animations="disabled")

    with page.expect_download() as download:
        panel.get_by_role("button", name="Export report").press("Enter")
    file_path = download.value.path()
    content = file_path.read_text()
    assert download.value.suggested_filename.endswith(".html")
    assert "Corrected" in content and "Earlier decisions" in content
    assert SECOND.replace("'", "&#x27;") in content
    assert FIRST in content

    with TemporaryDirectory(prefix="proviso-exported-report-") as scratch:
        report_path = Path(scratch) / download.value.suggested_filename
        download.value.save_as(report_path)
        report = context.new_page()
        report.goto(report_path.as_uri())
        report_article = report.locator('article[id^="source-"]').filter(has_text="may disclose source code")
        link = report_article.get_by_role("link", name="Open exact source in Proviso")
        href = link.get_attribute("href")
        assert parse_qs(urlsplit(href).query)["page"] == ["2"]
        link.click()
        reader = report.get_by_role("dialog")
        expect(reader).to_have_accessible_name("Source code amendment.pdf")
        expect(reader.locator("mark")).to_contain_text("Section 2 is replaced")
        expect(reader.locator("#contract-source-meta")).to_contain_text("Page 2 · Revision 1")
        report.close()

    page.goto(f"{base}/?view=contracts&matter={matter}")
    page.get_by_role("link", name=QUESTION, exact=True).click()
    panel = page.get_by_role("region", name="Review and export")
    panel.get_by_role("button", name="Review findings").press("Enter")
    expect(panel.get_by_label("Finding", exact=True)).to_be_visible()
    panel.get_by_label("Finding", exact=True).select_option(label="Amendment replaces §2")
    expect(panel.get_by_label("Reviewer note")).to_have_value(SECOND)
    expect(panel.get_by_text("Corrected · Revision 2", exact=True)).to_be_visible()
    panel.get_by_text("Earlier decisions", exact=True).click()
    expect(panel.get_by_text(FIRST, exact=True)).to_be_visible()
    assert not errors, errors
    context.close()
    print(f"{viewport['width']}px: correction history, saved review, report and exact source link verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="proviso-review-reports-") as scratch:
        os.environ["PROVISO_MATTERS_DB"] = str(Path(scratch) / "matters.sqlite3")
        with workspace(False) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            for width, height in ((1440, 1000), (390, 900)):
                walkthrough(browser, base, {"width": width, "height": height}, args.screenshots)
            browser.close()


if __name__ == "__main__":
    main()
