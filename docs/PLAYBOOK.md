# Editable NDA review playbook

Start `python -m proviso_app --demo` and open [What-if](http://127.0.0.1:8765/?view=what-if). Choose the bundled illustrative consultant NDA. The **Contract outcome** shows the cited contract conditions. **Team policy** shows your internal review guidance under the same facts.

Choose **Edit playbook** in the Team policy panel. The editor has three trigger conditions.

| Trigger | Default team response |
| --- | --- |
| Every consultant disclosure | Record the purpose and recipient in the matter file |
| Need to know or the undertaking is unconfirmed | Prepare an internal summary while confirming the safeguard |
| Material includes source code | Ask the security lead to review the proposed disclosure |

Set any trigger to **Requirement**, **Fallback**, **Escalation**, or **Off**, and edit up to 240 characters of guidance. **Off** disables the preference and retains its draft text. An unconfirmed safeguard means the circumstance is False or Unknown. The source-code preference applies when source code is True. Each valid change creates a local revision. The policy guidance describes team actions. Verified contract evidence stays in the Contract outcome and original citation links.

## Export and replay

1. Set the four circumstances to **True**. Change the source-code escalation to a fallback and save.
2. Export the decision receipt, then edit the source-code preference again. The new team guidance appears beside the same contract conditions.
3. Replay the exported receipt. It loads the older team guidance alongside the original facts and exact evidence. The policy panel identifies the receipt revision. Editing a circumstance or saving a playbook applies the current revision to the active scenario.

The local project stores playbook revisions in `workspace/playbooks.sqlite3`. The optional `PROVISO_PLAYBOOK_DB` environment variable selects a different local database file. New receipts embed the policy snapshot and its fingerprint, and replay resolves that exact revision in this file. Keep the database when moving a local playbook to another copy. A receipt referencing an unavailable revision reports that revision as unavailable. What-if 1.1 contract-only receipts replay as **Contract-only receipt**. The receipts provide reproducible records, with no identity verification or signature.

The triggers and evidence are scoped to the bundled illustrative NDA. Guidance is manually edited and evaluated locally.

## Verification

Run `make smoke-playbook` with Playwright and Chromium installed. If needed, set `CHROME_PATH` to a compatible executable. The test uses isolated temporary databases. It exercises keyboard editing, a fallback changed to an escalation, exact §5.1 highlighting, receipt replay after an edit and a restart, compatibility with the v1 example, missing revisions, invalid guidance, a stale edit, and an empty policy. A local HydraDB setup can run the live browser path with `python -m experiments.smoke_playbook --live`.
