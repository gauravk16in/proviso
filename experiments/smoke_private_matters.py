"""Walk through private PDF upload and permanent citations on desktop and mobile."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from .smoke_what_if import workspace

CLAUSE = "This duty survives termination for three years."


def walkthrough(browser, url, viewport, name, screenshots):
    context = browser.new_context(viewport=viewport)
    source_page = context.new_page()
    source_page.set_content(
        "<p>1. The recipient shall protect confidential information.</p>"
        f'<p style="break-before: page">2. {CLAUSE}</p>',
    )
    original = source_page.pdf()
    source_page.close()

    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator("#ask-workspace > summary").click()
    page.get_by_role("link", name="Private matters").click()
    page.get_by_label("Matter name").fill(name)
    page.get_by_role("button", name="Create matter").click()
    expect(page.get_by_role("heading", name=name)).to_be_visible()
    page.get_by_label("Contract file").set_input_files({
        "name": "Vendor NDA.pdf", "mimeType": "application/pdf", "buffer": original,
    })
    page.get_by_role("button", name="Upload document").click()
    expect(page.get_by_role("heading", name="Vendor NDA.pdf · Revision 1")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    citation = page.get_by_role("button", name=CLAUSE, exact=False)
    citation.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.locator("mark")).to_contain_text(CLAUSE)
    expect(dialog.get_by_text("Page 2 · Revision 1", exact=False)).to_be_visible()
    if screenshots:
        page.screenshot(path=screenshots / f"private-matters-citation-{viewport['width']}.png", animations="disabled")
    citation_url = page.url
    page.reload()
    expect(dialog.locator("mark")).to_contain_text(CLAUSE)
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(citation).to_be_focused()

    page.get_by_label("Save as").select_option(label="Vendor NDA.pdf · New revision")
    page.get_by_label("Contract file").set_input_files({
        "name": "Vendor NDA revision.txt", "mimeType": "text/plain",
        "buffer": b"This duty survives termination for four years.",
    })
    page.get_by_role("button", name="Upload document").click()
    expect(page.get_by_role("heading", name="Vendor NDA revision.txt · Revision 2")).to_be_visible()
    page.goto(citation_url)
    expect(dialog.locator("mark")).to_contain_text(CLAUSE)
    page.keyboard.press("Escape")
    with page.expect_download() as download:
        page.get_by_role("link", name="Download original").click()
    assert download.value.path().read_bytes() == original

    other = browser.new_page(viewport=viewport)
    other.goto(citation_url)
    expect(other.get_by_role("status")).to_have_text("Matter not found.")
    expect(other.get_by_role("dialog")).to_be_hidden()
    other.context.close()
    assert not errors, errors
    context.close()
    print(f"{viewport['width']}px: upload, page citation, revision, download and browser isolation verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="proviso-matters-smoke-") as scratch:
        os.environ["PROVISO_MATTERS_DB"] = str(Path(scratch) / "matters.sqlite3")
        with workspace(False) as url, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            for width, height in ((1440, 1080), (390, 900)):
                walkthrough(browser, url, {"width": width, "height": height}, f"Vendor matter {width}", args.screenshots)
            browser.close()


if __name__ == "__main__":
    main()
