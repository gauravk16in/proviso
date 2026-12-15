# Proviso Chat 1.15 release candidate

Proviso’s user-facing workflow starts in Chat. Attach an agreement, ask about its wording, and select an inline citation to read the highlighted text in the document drawer. The drawer also opens older revisions, attaches an amendment or team policy, and reopens saved reviews. The underlying matter ID scopes documents and permissions. Users do not create a matter before uploading.

## Feature inventory

| Feature | Available in this candidate | Remaining work |
| --- | --- | --- |
| Upload in chat | Text PDFs, TXT and Markdown up to 5 MB. The first successful upload creates its access scope in the same transaction. Failed uploads leave no empty scope. | Scanned PDFs need OCR. Background ingestion, progress and cancellation for long uploads are future work. |
| Questions and follow-ups | Evidence retrieval over the selected agreement and explicitly attached files. The hosted path sends bounded evidence and recent user turns to Gemini. The composer has a What-if shortcut. | Live verification of fact application and longer conversation continuity. Automatic persistence of unsaved chats. |
| Evidence and visualisation | Clickable source cards and inline citations, an exact-text drawer, and visually linked numbered clauses when the retrieved provisions have explicit relationships. | Broader document mapping and additional accessibility/browser checks. |
| Amendments and revisions | Upload a new revision, switch revisions, or compare one amendment using an optional review date. Exact source links resolve to a pinned revision. | Lettered subclause replacement with Schedule A, and competing amendments. |
| Team policy | Attach an explicitly selected policy revision. Policy sources have their own label and remain separate from contractual evidence. | Validate policy applicability and conflicts on larger collections. |
| Review and export | Review, correct, or reject findings, then export a source-linked report. Validated Gemini drafts can be saved and reviewed with their evidence. | Independent legal review of correct and incorrect outcomes. |
| Hosted chat | HTTPS-only configured origin, named accounts, scoped documents, server-side Gemini, no model tools, bounded requests, and no local fallback for supported hosted generation. | Self-serve identity, deployed isolation and load, live provider verification, retention/backups, and rollout. |

## Test the interface

From the extracted project, start the existing local preview with `python -m proviso_app --demo` and open [Proviso Chat](http://127.0.0.1:8765/?view=chat). Attach the four fictional fixtures from `verification/ask-qa/fixtures/`. Open **Documents** after the first attachment to add its amendment and policy. Use a separate account for fixture D when testing isolation.

```sh
python -m pip install -r requirements-hosted-chat.txt pytest playwright
make test
python -m experiments.verify_ask_fixtures --chat --output /tmp/proviso-chat-traces.json
python -m experiments.smoke_chat_release
python -m experiments.measure_chat_staging
```

Use Playwright’s Chromium or set `CHROME_PATH`. The browser test uses a local preview. The staging measurement uses the hosted application configuration with a fake provider.

## Signed-in HTTPS staging

Use a disposable staging database on a persistent volume and a trusted TLS reverse proxy. Start with one ASGI worker. The in-process Gemini limit allows at most two concurrent calls, six attempts per account per minute and 18 per minute per worker. Distributed quotas are a public rollout dependency.

Provision named accounts with `python -m proviso_app.pilot_accounts add <username>` using the same database and staging configuration as the app. Supply these settings in the hosting service. Keep the API key in its secret store.

| Setting | Value |
| --- | --- |
| `PROVISO_HOSTED_CHAT` | `1` |
| `PROVISO_PUBLIC_ORIGIN` | Exact HTTPS origin without a trailing slash |
| `PROVISO_MATTERS_DB` | Absolute path on the persistent staging volume |
| `PROVISO_GEMINI_MODEL` | A Gemini generateContent model enabled for the project |
| `GEMINI_API_KEY` | Server-side secret |

Run `uvicorn proviso_app.server:app --host 127.0.0.1 --port 8765 --proxy-headers --no-access-log` behind the local proxy. Preserve the public Host header and forward the HTTPS scheme from a trusted proxy. If proxy and app run on separate hosts, configure the host’s private network and Uvicorn’s explicit trusted proxy list. Hosted mode serves Chat for app entry links and rejects legacy workspace APIs and pages. This candidate requires named accounts.

Use synthetic documents for staging. Google says not to submit sensitive, confidential, or personal information to unpaid Gemini services. Confirm the project’s provider tier and data terms before allowing private uploads. [Gemini API terms](https://aistudio.google.com/docs/terms#data-use-unpaid)

Only selected evidence, the question, and bounded prior user turns enter the model request. The draft receives no tools. Document instructions are treated as data. The server rejects unknown citation references and citations that cross policy and contract categories. These checks limit what the model can access and what it can cite. Live prompt-injection resistance and claim accuracy still need testing.

## Test register

| Step | Observed in 1.15 | Still required |
| --- | --- | --- |
| 1 | Feature inventory above. | Update after live staging checks. |
| 2 | Four synthetic fixtures, plus missing-section and conflicting-amendment variants generated during replay. | Add other document types as support expands. |
| 3 | T01–T15: eight passed and seven blocked. | T03–T05 require live validation of applying user facts. T08–T10 and T14 require richer amendment handling. |
| 4 | 101 citation occurrences checked against stored text and revision. Browser checked the highlighted evidence and keyboard return. | Deployed browser compatibility and PDF/OCR cases listed in the wider test plan. |
| 5 | Two named accounts exercised the hosted configuration. Other-account documents were excluded before the mock provider call. | Repeat at the deployed origin with reviewer grants and revocation. |
| 6 | Invalid upload rollback, provider timeout, invalid draft rejection, retry, and cancellation on disconnect passed. | Exercise actual provider cancellation and storage or network interruption in staging. |
| 7 | Version, exact citation, standard amendment comparison, and source-linked report flows passed. | Resolve the blocked amendment cases. |
| 8 | Dummy instruction entered the mock provider as evidence. An invalid citation was rejected and other-account evidence never reached the provider. | Test live Gemini responses under indirect and direct prompt injection. |
| 9 | Automated route tests, fixture replay, Chromium workflow, and a bounded load harness. | Add deployed workflow checks and a live model suite. |
| 10 | Local hosted configuration with a 150 ms mocked provider. At one request, one completed in 160 ms. At five simultaneous requests, two completed, with a median of 180 ms, and three were throttled. | Run on the deployed stack with live provider quotas and actual upload, latency and spend data. |
| 11 | Replayed the frozen held-out retrieval comparison from cached scores. All required evidence was found for 87.16% of questions in the graph-assisted arm and 85.91% in the strongest non-graph arm. | Evaluate the hosted answering path using a fixed Gemini snapshot and equivalent retrieval inputs. |
| 12 | T02 and T13 are examples for a reviewer to verify. T04 and T09 are examples of gaps for the reviewer to inspect. | A human legal reviewer needs to assess both types. |

The holdout replay measures the earlier research retriever. It does not measure the Gemini chat candidate’s answer quality. The fixture traces and cached comparisons accompany the candidate.

**Public status:** staging candidate. Public launch still depends on self-service access, live quality and security checks, the outstanding amendment workflows, and legal review.
