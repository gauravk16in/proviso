"""Exercise the exact simulator browser entry point with the public fixture."""
from contextlib import contextmanager
import argparse
from itertools import product
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from time import sleep
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

FACTS = ("need-to-know", "undertaking-signed", "includes-source-code", "prior-written-consent")


@contextmanager
def workspace(live, playbook_db=None, feedback_db=None, *, pilot=False):
    with tempfile.TemporaryDirectory(prefix="proviso-browser-") as scratch:
        path = playbook_db or Path(scratch) / "playbooks.sqlite3"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        args = [sys.executable, "-m", "proviso_app", "--port", str(port)]
        if pilot:
            args.append("--pilot")
        elif not live:
            args.append("--demo")
        env = {
            **os.environ, "PROVISO_PLAYBOOK_DB": str(path),
            "PROVISO_FEEDBACK_DB": str(feedback_db or Path(scratch) / "feedback.sqlite3"),
        }
        server = subprocess.Popen(args, stdout=subprocess.DEVNULL, env=env)
        try:
            for _ in range(120):
                try:
                    with urlopen(url, timeout=1):
                        break
                except OSError:
                    sleep(0.1)
            else:
                raise RuntimeError("Loopback app failed to start")
            yield url
        finally:
            server.terminate()
            server.wait(timeout=10)


def is_evaluation(response):
    return response.url.split("?", 1)[0].endswith("/api/what-if/evaluate")


def change(page, field, value):
    with page.expect_response(is_evaluation) as pending:
        page.locator("#fact-" + field).select_option(value)
    response = pending.value
    assert response.ok, response.text()
    expect(page.locator("#receipt-export")).to_be_enabled()
    return response.json()


def import_receipt(page, payload):
    with page.expect_file_chooser() as pending:
        page.get_by_role("button", name="Replay receipt").click()
    with page.expect_response(lambda r: r.url.endswith("/api/what-if/replay")) as replay:
        pending.value.set_files({
            "name": "decision.json", "mimeType": "application/json", "buffer": json.dumps(payload).encode(),
        })
    return replay.value


def browser_walkthrough(page, url, live, output=None):
    page.goto(url + "/?view=what-if")
    expect(page.get_by_role("heading", name="Disclose to an external consultant")).to_be_visible()
    expect(page.get_by_role("heading", name="More facts needed")).to_be_visible()
    graph = "Live HydraDB via SelfGraph" if live else "Illustrative in-memory graph"

    for field in FACTS[:3]:
        data = change(page, field, "true")
    assert data["graph_source"] == graph
    expect(page.get_by_text("Confirm prior written consent from the discloser before sharing source code.")).to_be_visible()
    for value, heading in [
        ("false", "Conditions outstanding"),
        ("true", "Cited conditions met"),
        ("unknown", "More facts needed"),
    ]:
        data = change(page, FACTS[3], value)
        expect(page.get_by_role("heading", name=heading)).to_be_visible()
        expect(page.get_by_text("Legitimate need to know", exact=True)).to_be_visible()
        expect(page.get_by_text("Written confidentiality undertaking", exact=True)).to_be_visible()
        citation = page.get_by_role("button", name="Open exact consent wording")
        citation.click()
        expect(page.locator(".span-row.focused mark")).to_have_text("unless the Discloser gives prior written consent.")
        back = page.get_by_role("button", name="Back to review")
        if page.viewport_size["width"] < 600:
            expect(back).to_be_in_viewport()
        back.click()
        expect(citation).to_be_focused()

    with page.expect_download() as download:
        page.get_by_role("button", name="Export receipt").click()
    receipt = json.loads(download.value.path().read_text())
    assert receipt == data["receipt"]
    if output is not None:
        output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    doc = page.request.get(url + "/api/document/" + receipt["document"]["id"]).json()
    evidence = receipt["result"]["exact_evidence"]
    for item in evidence.values():
        assert doc["text"][item["start"]:item["end"]] == item["text"]
    for start, _, end in receipt["result"]["dependencies"]:
        assert start in evidence and end in evidence

    change(page, FACTS[3], "false")
    replay = import_receipt(page, receipt)
    assert replay.ok, replay.text()
    assert replay.json() == data
    expect(page.locator("#fact-prior-written-consent")).to_have_value("unknown")
    expect(page.locator("#receipt-status")).to_have_text("Receipt matched the source version, facts, and outcome.")
    assert import_receipt(page, {**receipt, "receipt_id": "tampered"}).status == 409
    expect(page.locator("#what-if-error")).to_contain_text("Receipt replay did not match")
    expect(page.get_by_role("heading", name="More facts needed")).to_be_visible()

    change(page, FACTS[2], "false")
    expect(page.get_by_role("heading", name="Cited conditions met")).to_be_visible()
    expect(page.get_by_text("Outside scope", exact=True)).to_be_visible()

    page.locator("#what-if-documents summary").click()
    page.get_by_role("button", name="Common Paper Mutual NDA", exact=False).click()
    expect(page.get_by_role("button", name="Open the illustrative NDA")).to_be_visible()
    expect(page.get_by_role("button", name="Export receipt")).to_be_hidden()
    page.get_by_role("button", name="Open the illustrative NDA").click()
    expect(page.get_by_role("heading", name="Cited conditions met")).to_be_visible()
    assert page.locator("body").evaluate("(body) => body.scrollWidth <= window.innerWidth")
    print(f"{page.viewport_size['width']}px: {graph}; facts, exact sources, receipt and fixture boundary verified")


def keyboard_walkthrough(page, url):
    page.goto(url + "/?view=review")
    review = page.get_by_role("button", name="Clause review")
    expect(review).to_be_visible()
    review.focus()
    page.keyboard.press("Tab")
    scenario = page.get_by_role("button", name="What-if", exact=True)
    expect(scenario).to_be_focused()
    page.keyboard.press("Enter")
    expect(scenario).to_be_focused()
    expect(page.get_by_role("heading", name="More facts needed")).to_be_visible()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Matter review", exact=True)).to_be_focused()
    page.keyboard.press("Tab")
    first = page.get_by_label("The consultant needs to know", exact=True)
    expect(first).to_be_focused()
    with page.expect_response(is_evaluation):
        page.keyboard.press("ArrowDown")
    expect(first).to_have_value("true")
    expect(first).to_be_focused()
    expect(page.locator("#receipt-export")).to_be_enabled()
    page.keyboard.press("Tab")
    expect(page.get_by_label("The consultant signed the written undertaking")).to_be_focused()

    change(page, "undertaking-signed", "true")
    change(page, "includes-source-code", "true")
    change(page, "prior-written-consent", "false")
    link = page.get_by_role("button", name="Open exact consent wording")
    link.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".span-row.focused")).to_be_focused()
    expect(page.locator(".span-row.focused mark")).to_have_text("unless the Discloser gives prior written consent.")
    page.keyboard.press("Escape")
    expect(link).to_be_focused()
    page.get_by_role("button", name="Export receipt").focus()
    with page.expect_download() as download:
        page.keyboard.press("Enter")
    receipt = json.loads(download.value.path().read_text())
    assert receipt["facts"]["prior_written_consent"] == "false"
    change(page, "prior-written-consent", "true")
    page.get_by_role("button", name="Replay receipt").focus()
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Enter")
    with page.expect_response(lambda r: r.url.endswith("/api/what-if/replay")) as replay:
        chooser.value.set_files({
            "name": "decision.json", "mimeType": "application/json", "buffer": json.dumps(receipt).encode(),
        })
    assert replay.value.ok, replay.value.text()
    expect(page.get_by_role("heading", name="Conditions outstanding")).to_be_visible()
    assert not page.get_by_role("button", name="Research tools").is_visible()
    summary = page.locator("#what-if-evidence summary")
    summary.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#sim-research")).to_be_visible()
    expect(page.locator("#sim-evaluation")).to_be_visible()
    focus = scenario.evaluate("(button) => getComputedStyle(button).transitionDuration")
    assert focus == "0s", focus
    print("Keyboard tab order, focus retention, exact source/Escape, export/replay and disclosure verified under reduced motion")


def capture(browser, url, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, width, height in [("Desktop", 1440, 1140), ("Mobile", 390, 1040)]:
        mobile = name == "Mobile"
        page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=mobile,
                                device_scale_factor=1, reduced_motion="reduce")
        page.goto(url + "/?view=what-if")
        expect(page.get_by_role("heading", name="More facts needed")).to_be_visible()
        for field in FACTS[:3]:
            change(page, field, "true")
        change(page, FACTS[3], "false")
        if not mobile:
            page.get_by_role("button", name="Open exact consent wording").click()
            expect(page.locator(".span-row.focused mark")).to_be_visible()
        else:
            page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=directory / f"Proviso-What-if-{name}.png", animations="disabled")
        page.close()


def truth_table(page, url):
    for values in product(("true", "false", "unknown"), repeat=4):
        facts = dict(zip((fact.replace("-", "_") for fact in FACTS), values, strict=True))
        a, b, code, consent = values
        blocked = "false" in (a, b) or (code == "true" and consent == "false")
        unknown = "unknown" in (a, b, code) or (code == "true" and consent == "unknown")
        expected = "blocked" if blocked else "unknown" if unknown else "met"
        response = page.request.post(url + "/api/what-if/evaluate", data=facts)
        assert response.ok and response.json()["receipt"]["result"]["status"] == expected, values
    print("All 81 fact combinations verified in the illustrative rule table")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with workspace(args.live) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        desktop = browser.new_page(viewport={"width": 1280, "height": 900})
        browser_walkthrough(desktop, url, args.live, args.receipt)
        if not args.live:
            truth_table(desktop, url)
            mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            browser_walkthrough(mobile, url, False)
            keyboard = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
            keyboard_walkthrough(keyboard, url)
        if args.screenshots:
            capture(browser, url, args.screenshots)
        browser.close()


if __name__ == "__main__":
    main()
