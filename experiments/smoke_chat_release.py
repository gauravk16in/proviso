"""Verify that the document review workflow stays in Proviso Chat."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from .smoke_uploaded_ask import ask
from .smoke_what_if import workspace

FIXTURES = Path(__file__).resolve().parents[1] / "verification" / "ask-qa" / "fixtures"


def attach(page, button, file, *, primary=False):
    with page.expect_file_chooser() as picker:
        button.click()
    with page.expect_response(lambda response: response.request.method == "POST" and "/documents?" in response.url) as uploaded:
        picker.value.set_files(file)
    assert uploaded.value.ok, uploaded.value.text()
    expect(page.get_by_role("dialog", name="Documents")).to_be_hidden()
    if primary:
        expect(page.locator("#ask-matter-caption")).to_contain_text("A-base-nda.txt")


def walkthrough(browser, base, viewport):
    page = browser.new_page(viewport=viewport)
    page.goto(base + "/?view=chat")
    expect(page.get_by_role("heading", name="Ask about your documents")).to_be_visible()
    expect(page.get_by_role("link", name="Private matters")).to_be_hidden()
    expect(page.get_by_role("button", name="Attach document", exact=False)).to_be_enabled()
    with page.expect_file_chooser() as failed:
        page.locator("#chat-attach").click()
    with page.expect_response(lambda response: "/api/private/chat/documents?" in response.url) as rejected:
        failed.value.set_files({"name": "broken.pdf", "mimeType": "application/pdf", "buffer": b"bad bytes"})
    assert rejected.value.status == 400
    expect(page.locator("#chat-status")).to_contain_text("valid document")
    attach(page, page.locator("#chat-attach"), FIXTURES / "A-base-nda.txt", primary=True)
    answer = ask(page, "Can we share with a consultant?")
    expect(answer).to_contain_text("every condition in §4")
    expect(page.get_by_text("Clause links", exact=True)).to_be_visible()
    panel = page.locator("[data-current]").get_by_text("Clause links", exact=True)
    panel.click()
    page.locator("[data-current]").get_by_role("button", name="§4", exact=True).click()
    expect(page.get_by_role("dialog").locator("mark")).to_have_text("§4 Conditions")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Documents", exact=True).click()
    attach(page, page.get_by_role("button", name="Attach team policy"), FIXTURES / "C-team-playbook.txt")
    answer = ask(page, "What should I do before sharing source code?")
    expect(answer).to_contain_text("Team policy")
    expect(answer).to_contain_text("Obtain internal security approval.")
    expect(answer).to_contain_text("prior written consent")
    cite = answer.get_by_role("button", name="Source 4: Team policy")
    cite.click()
    expect(page.get_by_role("dialog").locator("#ask-source-title")).to_have_text("C-team-playbook.txt")
    page.keyboard.press("Escape")
    page.locator("[data-current]").get_by_role("button", name="Review findings").click()
    expect(page.locator("[data-current]").get_by_role("button", name="Export report")).to_be_visible()
    page.get_by_role("button", name="Documents", exact=True).click()
    reviews = page.get_by_role("dialog").get_by_role("link", name="What should I do before sharing source code? · r1")
    expect(reviews).to_be_visible()
    attach(page, page.get_by_role("button", name="Attach amendment"), FIXTURES / "B-amendment.txt")
    expect(page.locator("#ask-thread-case")).to_contain_text("Amendment r1")
    expect(ask(page, "Can Cedar Consulting share source code?")).to_contain_text("couldn’t determine")
    assert "view=chat" in page.url and page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.context.close()
    print(f"{viewport['width']}px: attachment, invalid upload recovery, evidence drawer, policy, reviews, and amendments stayed in chat")


def main():
    with TemporaryDirectory(prefix="proviso-chat-browser-") as temp:
        os.environ["PROVISO_MATTERS_DB"] = str(Path(temp) / "chat.sqlite")
        with workspace(False) as base, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
            for width in (1440, 390):
                walkthrough(browser, base, {"width": width, "height": 930})
            browser.close()


if __name__ == "__main__":
    main()
