# Proviso supervised pilot

This build runs on the host machine and listens on the local loopback interface. Use separate browser profiles for the matter owner and reviewers on that machine. Start with training contracts written for the pilot or documents the matter owner is authorized to use. Provision accounts directly on the host. The pilot database is separate from the regular demo database by default.

## Start a session

From the extracted project root, use Python 3.12 and the local app environment.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r proviso_app/requirements.txt
.venv/bin/python -m proviso_app.pilot_accounts add pilot-owner
.venv/bin/python -m proviso_app.pilot_accounts add pilot-reviewer
.venv/bin/python -m proviso_app --pilot
```

Open [Private matters](http://127.0.0.1:8765/?view=contracts) and sign in. The CLI prompts for a password of 15–128 characters. Use a unique password and share it with the intended participant through your usual private channel. Use `pilot_accounts disable <username>` to disable an account and end its sessions. Enter that command with the same database environment as the server.

The owner can upload and delete documents and grant or revoke a reviewer by username. A reviewer can open granted matters, ask questions, annotate findings, and export reports. The owner can see the reviewer account attached to new decisions. Each exported report includes exact passages and can be read offline.

## 25-minute reviewer session

1. Use the supplied test NDA and amendment, or equivalent authorized files. Ask about adviser disclosures both before and after the amendment date.
2. Open the governing rule and qualifier citations. Record any missed clause, missing definition, incomplete exception, incorrect date assumption, or citation that opens the wrong passage.
3. Correct one finding and reopen it from **Saved reviews**. Export a report and follow its links to both revisions.
4. Report where work had to be redone and whether any mistake could have changed the decision. Capture document and clause identifiers, avoiding contract text in shared feedback.
5. Record the participant's role, test scenario, time, finding, impact, and result in the tracker. Have the supervising reviewer inspect findings before relying on them. Revoke access and remove training uploads after the session.

Use [PILOT_FEEDBACK.csv](PILOT_FEEDBACK.csv) for the findings. The automated rehearsal uses three fictional accounts and measures browser execution time. Record actual participant times and feedback separately.

## Data handling

- Pilot originals, extracted text, accounts, access grants, saved reviews, and decisions are stored under `workspace/pilot/matters.sqlite3`. An explicitly configured `PROVISO_MATTERS_DB` overrides that path. Accounts use salted scrypt password hashes and expiring server-side sessions. [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- **Delete document** removes its revisions and saved reviews or decisions that depend on them. Independently downloaded reports and backups are separate copies and follow the owner's retention policy. Browser profiles may retain already-open pages or exported files.
- Uploaded files and pilot questions are processed on the local machine. The pilot launcher limits the application to its private-matter workflow. An applicable date or actual signature can still require human verification.

## Invitation draft

> I’m running a short, supervised test of Proviso’s NDA review workflow. We’ll use a training NDA and amendment to check whether its citations make review easier. Please plan for 25 minutes. I’ll provide the local sign-in and files at the session. We’ll record workflow feedback and missed evidence without putting private contract text in the tracker.
