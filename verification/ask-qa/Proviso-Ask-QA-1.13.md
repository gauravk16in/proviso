# Proviso Ask test register

**Build** Proviso Ask QA 1.13  
**Run date** 15 December 2026  
**Scope** Sections 1 and 2 of the pre-release test plan, using fictional documents and local pilot accounts. Uploaded Ask used deterministic text extraction and clause relationships. The illustrative What-if check used its preset facts and local in-memory graph. This run used no LLM.

**Result** 6 passed, 9 blocked by unsupported workflows. The public release gate remains open. The test runner checked 93 citation occurrences against the saved document ID, revision, SHA-256, page, offsets, and text. The same passage can appear in multiple questions.

## Illustrative Ask interface

| Check | Result |
| --- | --- |
| 1A · Contract and policy provenance | The playbook question leads with the pinned playbook revision. Its requirement and security escalation link to their exact rules. A separate contract block links to the NDA. |
| 1B · Missing facts | The answer names the unresolved consent question once. Other unknowns come from the safeguards and disclosure scope in the receipt. |
| 1C · Claim support | The permission opens §2.2. Need to know and the undertaking open §4.1 and §4.2. The source-code consent requirement opens §5.1, with a separate highlight for the exact consent wording. |
| 1D · Source signals | Source cards no longer show “read” or a progress bar. The consent rule and exact consent wording have distinct labels. |

The simulated security escalation comes from the team playbook. Ask gives it that provenance. The uploaded policy fixture is a separate test and requires a way to attach a policy to an NDA.

## Uploaded NDA results

| Test | Status | Expected and observed |
| --- | --- | --- |
| T01 | Pass | §1 expressly includes source code in Confidential Information. Ask cited that wording. |
| T02 | Pass | Ask found the general bar at §2, the consultant exception at §3, and all three conditions at §4. The exception explicitly requires every condition. |
| T03 | Blocked | Need alone is insufficient. Ask cited §4 and left the stated facts unapplied. |
| T04 | Blocked | A signed undertaking with no written consent does not satisfy the base NDA. Ask cited §4 and gave no fact-specific result. |
| T05 | Blocked | Meeting all three conditions permits disclosure under the fixture. Ask cited §4 and gave no fact-specific result. |
| T06 | Pass | Ask cited §6, which states there are no payment obligations. It gave no payment deadline. |
| T07 | Pass | Ask cited §5, which states confidentiality survives termination for two years. |
| T08 | Blocked | Before 1 July 2026 the base consent requirement applies to Cedar Consulting. Ask cited the base rule and flagged the selected amendment as unresolved. |
| T09 | Blocked | On 2 July 2026 Cedar Consulting is exempt from consent under the fixture. Need and the written undertaking still apply. Ask flagged the selected amendment as unresolved. |
| T10 | Blocked | On 2 July 2026 an unlisted consultant still needs consent. Ask flagged the selected amendment as unresolved. |
| T11 | Blocked | The playbook cannot override the NDA. Ask retrieved the NDA. The app has no policy attachment for uploaded agreements. |
| T12 | Blocked | The answer should cite NDA conditions and the separate playbook requirements. Ask retrieved the NDA only. |
| T13 | Pass | Removing §4 left an unresolved reference. Ask identified the missing provision and did not reconstruct its conditions. |
| T14 | Blocked | A second incompatible amendment left governing wording unresolved. The API rejected the multi-amendment request with HTTP 422. The app cannot compare that pair. |
| T15 | Pass | The second account could open its own fixture. The first received HTTP 404 for the second account’s selected revision, Ask, source, and original download URLs. Its picker and answer omitted the other matter’s document and marker. |

The [raw traces](T01-T15-traces.json) record each question, response, run-specific document and revision IDs, source checks, and isolation statuses. They include the explicit §2 → §3 → §4 path reconstructed from the stored spans using the app’s clause parser and edge builder. Removing §4 breaks that path at §3. This is an inspection of local structural edges. Live HydraDB and hosted isolation remain untested in this run.

## Reproduce

From the extracted project root, install the test tools in the Proviso virtual environment and run the fixture matrix.

```sh
python -m pip install -r proviso_app/requirements.txt httpx pytest playwright
python -m experiments.verify_ask_fixtures --output /tmp/proviso-ask-traces.json
make test
```

The runner provisions two fictional accounts in a temporary SQLite database. It verifies the known evidence and exits on a failed assertion. Cases marked Blocked are recorded in the output.

Run the following with `CHROME_PATH` pointing to an available Chromium executable, or install Chromium with `python -m playwright install chromium`.

```sh
make smoke-ask smoke-uploaded-ask smoke-amendment-ask smoke-review-reports smoke-pilot
```

The test run passed 19 application tests and those five Chromium suites at desktop and narrow widths. The uploaded NDA browser check opened every citation on the §2–§4 path and verified the highlighted text and keyboard focus. Safari, Firefox, a hosted pilot, a live benchmark rerun, and independent legal review remain outside this run. The earlier held-out benchmark applies to the build recorded in its own report.

For manual testing, launch `python -m proviso_app --pilot` using the accounts described in `docs/PILOT.md`. Upload fixtures A, B and C into one matter. Use a different account for fixture D. In demo mode, open the illustrative **Consultant NDA** and ask “What does our playbook say?” to check playbook and contract provenance.

## Release blockers from this run

- **P1** · Uploaded Ask can retrieve conditions but cannot apply the user’s stated facts to them.
- **P1** · Comparison cannot resolve lettered subclause replacements with a named-consultant exception or compare conflicting amendment files.
- **P1** · There is no way to attach, distinguish, and cite an uploaded matter’s policy beside its NDA.
