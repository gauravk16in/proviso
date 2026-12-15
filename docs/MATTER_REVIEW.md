# Proviso Matter Review

Open [Matter review](http://127.0.0.1:8765/?view=matter) after starting `python -m proviso_app --demo`. Each example is fictional, and the workflows use the bundled contract text.

## Versions

Compare revision 1 of the consultant NDA with revision 2. The reviewed mapping shows modified, moved, added and removed text, retaining the exact clauses, source identities and revision digests. Open the source-code override to see the added project-register approval. The original need-to-know and written undertaking clauses move to §6. Revision 2 adds a separate disclosure-record requirement.

**Check a prior receipt** verifies the originally cited document and any pinned local playbook revision. It shows how the changes affect the recorded action and asks for a new fact when source-code approval requires it. A previous decision can still be replayed in What-if against revision 1. Revision 2 has a comparison workflow only.

## Reviewer notes

Open **Review before passage**, **Review after passage**, or **Reviewer notes**. Choose the revision and passage, and turn on **Save reviewer notes on this device**. Mark the exact evidence accepted, suggested for correction, or rejected. A correction or rejection needs a short reason. Saved notes are shown for that revision. Reopen a note to inspect its original citation, change its disposition, or remove it. Opting out stops new saves. Existing notes remain available for review and removal.

The notes are stored in `workspace/reviewer-feedback.sqlite3`. Set `PROVISO_FEEDBACK_DB` to choose another local file. The annotation key uses the document identity, revision digest, exact offsets and text fingerprint. Notes are displayed next to source wording as reviewer input. They do not change the contract text, refresh a playbook, affect retrieval, or alter a receipt.

## Conflicts

Select the 30-day Atlas deletion schedule and the 365-day Atlas archive retention schedule. Confirm both bind Nova Services, the same export records reached the archive, and there is no written instruction to retain. Enter a common termination date. The app displays **Evidenced incompatibility** when the deletion deadline falls within the retention period. Enter an optional planned deletion date to see how it falls relative to those periods.

Leave the party or records uncertain to see **Possible conflict** and the questions that remain. A confirmed written retention instruction triggers the cited deletion exception. The alternative 400-day deletion schedule presents a usable window once retention ends. Each result is scoped to the two selected schedules and the supplied facts. Treat independent duties and each document’s effective terms separately.

The comparison reads scope and exception references from each obligation’s typed graph links. Open **Scope and exceptions** to inspect both links and the exact wording. The graph runs in memory in the offline demo and through SelfGraph and HydraDB in live mode. Missing or truncated clause paths prevent a conflict decision. The calculator uses calendar dates from a shared termination event and the inclusive retention wording printed in the fixture. It does not resolve legal precedence or compare arbitrary uploaded agreements.

## Reproduce

Install the application requirements from the README. For browser checks install Playwright and Chromium, or set `CHROME_PATH` to your installed Chromium. Run `make smoke-matter`. This exercises the actual loopback entry point at desktop and 390-pixel widths, exact citation navigation and Escape return, local note persistence and revision isolation, prior receipt impact and replay, and all three conflict outcomes.

With a disposable local HydraDB started by the commands in [Integration](INTEGRATION.md), run `python -m experiments.smoke_matter --live`. The live browser checks use SelfGraph for the original receipt and exact Atlas obligation dependencies. Call `make smoke-playbook`, `make smoke-what-if` and `make smoke-product` for the earlier workflows.

These are functional checks on explicit fixtures. The earlier ContractNLI retrieval reports and archived answer results retain their own scope. The Atlas comparison has no matched held-back annotation set for measuring cross-contract retrieval, so the release reports no new retrieval or answer score for it.
