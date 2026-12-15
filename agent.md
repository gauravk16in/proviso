# Proviso Chat · Agent handoff

**Baseline** Proviso Chat 1.15 · 15 December 2026 · Signed-in staging candidate  
**Owner** Gaurav Kumar  
**Release decision** Public launch remains blocked. The hosted path was exercised in-process with a mock Gemini provider. Deployment, live model behavior and independent legal review are pending.

## Start here

Use the `Proviso-Decision-Desk/` directory from `Proviso-Chat-Staging-1.15.zip`. The original archive SHA-256 is `36e0a03440ea29b2560fee200c2905590acc7d6e65c11f7d873003dab4b3cd57`. This handoff covers the 1.15 staging candidate in this repository.

Read `docs/CHAT_RELEASE.md` for the feature inventory and the 12-step release register. Check `verification/chat-release/T01-T15-chat-traces.json` for actual requests, retrieved evidence and recorded gaps. Use `docs/21ST-PUBLISHER.md` for UI licensing and `docs/HOLDOUT_REVIEW.md` for the research protocol. Earlier release notes describe their own versions.

If Gaurav asks only for project context, read the handoff, confirm the current state and wait. For authorized implementation, take one requested step at a time, preserve the verified archive, and test through the user-facing entry point. Keep changes in the working copy and report the exact remaining gaps.

## Product direction

Proviso helps people answer legal-document questions from verifiable contract evidence. The public product should open directly into chat. A user attaches an agreement, asks about a planned action, checks the conditions and exceptions, changes the facts, and exports reviewable evidence. Keep these actions in the same conversation. A matter is the internal owner and access boundary created during upload. Users should never have to open a separate workspace or name a matter before asking.

The current focus is NDA review. General legal research, broad contract coverage, autonomous decisions and general-purpose chat are outside the verified scope. For unsupported requests, state the limitation or ask a focused question. A permission with conditions must stay conditional. Distinguish what the contract says, what the user claims, what the team requires and what remains unresolved. Show only missing facts supported by an actual provision.

**A representative task** is “Can we share source code with a consultant?” A useful answer makes the controlling restriction, exception, each required safeguard, and any unresolved facts independently checkable. The intended experience also includes visual clause links, What-if scenarios, playbooks, correction history and source-linked reports.

## Run the right entry point

Use Python 3.11 or 3.12. The release includes compiled frontend assets. From the project root, run the following for a clean development preview.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-hosted-chat.txt pytest playwright
python -m proviso_app --demo
```

Open **[Chat preview](http://127.0.0.1:8765/?view=chat)**. The preview uses local extraction. The bare demo URL opens the older illustrative Ask experience. Project Atlas tests deletion and retention conflicts. Consultant NDA tests safeguards, consent and playbook provenance. Neither fixture represents a new user's uploaded agreement.

For a local account rehearsal, set a disposable `PROVISO_MATTERS_DB`, provision accounts with `python -m proviso_app.pilot_accounts add reviewer1`, and run `python -m proviso_app --pilot`. Use `/?view=chat` for the chat UI. The pilot provides named accounts and owner/reviewer access. Keep account creation and the server on the same database.

### Hosted staging

Hosted mode serves Chat at `/` and restricts access to its configured HTTPS origin. It currently requires pre-provisioned accounts. Self-service access is a release requirement. Set these variables through the hosting service.

| Setting | Required value |
| --- | --- |
| `PROVISO_HOSTED_CHAT` | `1` |
| `PROVISO_PUBLIC_ORIGIN` | Exact HTTPS origin, no trailing slash |
| `PROVISO_MATTERS_DB` | Absolute SQLite path on persistent storage |
| `PROVISO_GEMINI_MODEL` | Enabled Gemini model supporting generateContent and the response schema |
| `GEMINI_API_KEY` | Server-side hosting secret supplied by Gaurav |

The documented single-worker command assumes a trusted TLS proxy on the same host. Preserve the public host and HTTPS scheme. For other topologies, review the platform's proxy configuration before deployment.

```sh
uvicorn proviso_app.server:app --host 127.0.0.1 --port 8765 --proxy-headers --no-access-log
```

Use public or fictional test documents. Keep keys, private contracts, user records, database files and sensitive traces out of chat, source control, frontend bundles and release archives. Gaurav will configure the key himself. The project requires separate authorization for model spending, publishing, pushing, deploying or external submissions. Confirm provider terms and data handling before using confidential material. [Gemini API terms](https://aistudio.google.com/docs/terms#data-use-unpaid)

## Code map

| Files | Responsibility |
| --- | --- |
| `proviso_app/server.py`, `proviso_app/chat_runtime.py`, `proviso_app/__main__.py` | FastAPI routing, origin and mode checks, static assets, local CLI and legacy inspection endpoints. |
| `proviso_app/static/ask.html`, `ask.ts`, `ask.css` in the same directory | Chat shell, composer, threads, selected versions, document drawer, upload roles, source cards and clause links. |
| `frontend/publisher-mount.tsx`, `frontend/publisher-theme.css` | React adapter and brand styling for the original publisher components. |
| `proviso_app/private_matters.py`, `proviso_app/pilot_accounts.py` | Session and access checks, upload transaction, immutable revisions, role grants, question snapshots and review persistence. |
| `proviso_app/nda_ask.py`, `experiments/legal_edges_v2.py`, `proviso_app/nda_amendment.py` | Local clause parsing, topic matching, structural references, qualifications and one-amendment comparison. |
| `proviso_app/chat_model.py` | Hosted Gemini request, untrusted evidence framing, structured response validation, timeouts, cancellation and per-process quotas. |
| `proviso_app/static/source-passage.js`, `proviso_app/static/ask-review.ts`, `proviso_app/private_review.py` | Highlighted evidence, corrections, review history and HTML report links. |
| `proviso_app/ask.py`, `proviso_app/simulator.py`, `proviso_app/playbook.py` | Illustrative workflows, scenario facts and pinned playbook receipts. Their rules are specific to the supplied examples. |

### Request and evidence flow

1. The composer posts raw file bytes to `POST /api/private/chat/documents?name=…`. The first successful upload creates a matter and its first revision in one transaction. Additional documents and revisions use `POST /api/private/matters/{matter_id}/documents`. Each new primary attachment starts a new scope. Use **Documents** for amendments, team policy and revised versions.
2. The upload accepts searchable PDF, UTF-8 TXT and Markdown up to 5 MiB. The parser caps PDFs at 100 pages and extraction at 120,000 characters and 800 spans. Check blank pages and partial extraction. Image-only documents need OCR. Original bytes and extracted text are separate.
3. The selected revision lives at `/api/private/matters/{matter_id}/documents/{document_id}/versions/{revision}`. Append `/ask` for a question, `/source/{key}` for exact evidence, `/original` for download and `/reviews` to save. Scope every read, write, traversal and export to the authenticated owner or eligible reviewer. Validate all secondary document IDs in the same matter.
4. Hosted drafting uses the selected evidence and up to four recent questions. Evidence text is capped at 24,000 characters. The model receives no tools. Each statement carries a contract or policy classification and evidence group numbers. The server validates response structure and checks those numbers against the supplied groups. A valid group number alone cannot establish that a claim follows from the cited words.
5. Preserve document ID, revision, SHA-256, page, original span keys, Unicode code-point offsets and exact wording. One visible citation can cover multiple lines of one clause on a page. The reader must verify and highlight every constituent span and restore keyboard focus on close. Preserve distinct citations across documents and pages.
6. Save a validated draft using the same server-generated evidence snapshot. Pending drafts have a 30-minute save window. Preserve review history, record corrections separately, and retain the original answer on reopen. Exported HTML contains excerpts and reviewer notes. Source links require access to the original revision. Verify deletion removes dependent review and pending-draft records, including policy references.

### UI and source constraints

- Preserve the Proviso wordmark, typography, spacing, warm neutral palette, green accents and existing chat controls. Extend the host adapter and app styles. Keep the licensed publisher sources and their notices intact. Use `docs/ASK-DESIGN.md` and `docs/21ST-PUBLISHER.md` as references.
- Edit TypeScript and source CSS. Regenerate the bundle with `npm --prefix frontend ci` followed by `npm --prefix frontend run build`. Ship the built assets. Exclude `node_modules`.
- Keep status labels truthful. A retrieved passage is distinct from a user-opened passage or a reviewer-confirmed finding. Avoid decorative confidence bars. Show whether text is contract wording, policy, or a Gemini draft.
- Test the full conversation at desktop and 390 px widths. Check keyboard focus, Escape, scrolling, long filenames, source switching and failures. Safari and Firefox remain open verification targets.

## Reproduce the checks

Use a disposable database. Install Chromium through `python -m playwright install chromium` or set `CHROME_PATH` to an installed Chromium executable. The first three commands below cover the current user-facing flow. The fourth measures a mocked in-process service. The final line checks legacy compatibility.

```sh
make test
python -m experiments.verify_ask_fixtures --chat --output /tmp/proviso-chat-traces.json
python -m experiments.smoke_chat_release
python -m experiments.measure_chat_staging
make smoke-ask smoke-uploaded-ask smoke-amendment-ask smoke-review-reports smoke-pilot
```

**Recorded 1.15 results** include 23 passing automated tests, desktop and narrow Chromium runs, and 101 citation occurrences checked against saved evidence. The synthetic matrix has **8 passes and 7 blocked cases**. The runner encodes current limitations as expected blocked states. A zero exit code can coexist with seven unresolved cases. Replace those branches with positive semantic and citation assertions as features land.

| Cases | Recorded outcome | What to verify |
| --- | --- | --- |
| T01, T02, T06, T07 | Pass | Definition, §2 → §3 → §4 disclosure chain, no payment obligation, and two-year survival. |
| T03–T05 | Blocked | Need alone is insufficient. Missing consent blocks the base agreement's consultant exception. All three facts satisfy the stated conditions within this fixture. |
| T08–T10 | Blocked | Apply §4(c) before and after 1 July 2026. Only the listed consultant receives the consent exception. Preserve §4(a) and §4(b). |
| T11, T12 | Pass with explicit policy selection | Show the policy's own citations and prevent it from overriding the contract. |
| T13 | Pass | Flag missing §4 without reconstructing it. |
| T14 | Blocked | The API currently rejects multiple amendments with HTTP 422. A future comparison should identify incompatible amendments and unresolved applicability. |
| T15 | Pass | The second account's document, source, original and Ask endpoints were inaccessible from the first account. Repeat against deployed infrastructure. |

The four synthetic files live under `verification/ask-qa/fixtures/`. Attach A as the primary agreement. Attach B as the amendment and C as the policy through **Documents**. Use a separate account for D. The test runner derives missing-section and conflicting-amendment variants.

**PDF regression** Use the combined Common Paper PDF and run `python -m experiments.smoke_uploaded_ask --common-paper-pdf /path/to/file.pdf`. The contractor question must keep all six lines of §2 together, including the line beginning “MNDA” about responsibility for compliance. Preserve the actual extracted text even when PDF spacing is imperfect. [Public test PDF](https://commonpaper.com/wp-content/uploads/2021/12/Mutual-NDA-public-2page.pdf)

## Next engineering work

Follow Gaurav's current request first. If continuing public-release work without a narrower assignment, address these in order.

1. **Apply facts to retrieved conditions.** Start with T03–T05. Keep each supplied fact scoped to the active conversation and document selection. Preserve unknowns and assumptions. Test negation, contradictory updates, reset and cross-chat isolation. The What-if button currently pre-fills a question. Avoid hardcoding the synthetic agreement or returning a blanket legal clearance.
2. **Resolve narrowly scoped amendments.** Locate the exact changed subclause, effective date, schedule entry and surviving conditions. Test the day before, the effective day, the day after, and an unlisted party. If competing amendments lack a resolution rule, expose both sources and leave the outcome open.
3. **Verify the actual hosted path.** Test self-service onboarding and recovery, permissions after logout and revocation, retention and deletion, quotas and backups. Exercise model errors and interrupted generation with controlled staging data. Ensure that unrelated and malicious instructions cannot cause broader retrieval or general-purpose answers. The dummy-instruction test uses a fixed mock response. Live model resistance remains unverified.
4. **Measure launch readiness.** The mock load test completed two of five simultaneous requests and throttled three. Run a realistic mixed workload on deployed staging and record latency, errors, rate limits, costs and resource use. At present each worker allows two simultaneous Gemini calls, six attempts per account per minute and 18 total per minute.
5. **Review before release.** Ask an authorized legal reviewer to inspect both correct and incorrect examples, including T02, T04, T09 and T13. Observe an unguided user uploading, questioning, verifying and exporting. Keep P0 privacy or unauthorized-action failures and P1 source, exception, data-integrity or core-workflow failures open until corrected and retested.

## Research and reporting boundaries

The hosted upload path uses local text and structural clause retrieval followed by optional evidence-based drafting when evidence exists. The older live HydraDB/SelfGraph experiments and the frozen research ranker have separate entry points. Preserve `study2/freeze.json`, the original study outputs and the held-out data boundaries. Use a fresh run name when replaying `python -m experiments.final_review holdout RUN_NAME` with the research dependencies.

The cached grouped holdout covered 106 NDAs and 1,802 questions, including 1,114 evidence-bearing questions. The matched text baseline achieved 93.69% evidence recall@5 and 85.91% complete evidence coverage. The graph-assisted research arm achieved 94.34% and 87.16%, respectively. Inspect `verification/chat-release/frozen-retrieval-replay.json` for comparisons and regressions. Measure live Gemini answer accuracy separately. Use a fixed model snapshot, matched source text, strong retrieval controls, graph ablations and disclosed costs.

When delivering a change, identify the build, what the user can do, which checks passed, any blocked cases and the next concrete release dependency. Keep public claims tied to the exact workflow tested.
