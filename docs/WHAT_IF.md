# What-if simulator

The simulator answers one question on the bundled illustrative consultant NDA. What do its cited conditions require if the recipient discloses confidential information to a professional external consultant? The scenario assumes the NDA is in effect and the purpose is solely to evaluate the proposed transaction. It is an illustration for reviewing the text, with no actual contract or parties.

1. Run `python -m proviso_app --demo` and open [What-if](http://127.0.0.1:8765/?view=what-if). The dashboard also opens it from the **What-if** tab.
2. Set need-to-know, signed undertaking and source code to **True**. Leave prior written consent **Unknown**. The result asks for consent to be confirmed.
3. Change consent to **False**. Under the facts shown, the source-code override bars disclosure. Change it to **True**. The cited conditions are now met. Need-to-know and the written undertaking remain required in either case.
4. Click **Open exact consent wording** and use **Back to review** to return to your place. **Scope and evidence** shows the purpose assumption and links between the permission, safeguards, override, and consent exception.
5. **Export receipt** and **Replay receipt** round-trip the facts and result. The included example leaves consent unknown. This is a reproducible decision record, and the checksum identifies its contents. It provides no signature, identity verification or independently verified facts.

The simulator uses three-valued facts. A known unsatisfied condition determines the outcome even when further facts are missing. When source code is excluded, the consent requirement is shown outside scope. Results are limited to the cited clauses and stated assumptions. Arbitrary contracts and legal precedence are outside this reviewed scope.

## Live graph

Use the local Bolt instructions in [Integration](INTEGRATION.md) or launch through the packaged Docker helper below. Open the same browser URL. The simulator inserts the fixture via SelfGraph, reads the required relationships back from HydraDB, and verifies each required path before it renders an outcome. An incomplete or unavailable live graph returns an error. The offline walkthrough checks the same relationships in memory. Both replay the same receipt because its inputs and exact citations are identical. The simulator does not require embeddings or a language model.

```sh
python -m pip install -r requirements-review.txt
python tools/run_study_db.py proviso_app
```

## Verification

Run `make smoke-what-if` after installing Playwright and its Chromium. Set `CHROME_PATH` to use a compatible local Chromium. The test starts the actual loopback application. It exercises the consent transitions, exact source highlights, receipt export and import, tamper rejection, the boundary on another public NDA, and all 81 fact combinations. The browser walkthrough passed at 1280 and 390 pixels offline. The same desktop workflow passed against a fresh native HydraDB through SelfGraph with Gemini disabled. For live testing with the local store already running, use `python -m experiments.smoke_what_if --live`.

The refreshed workspace places the decision beside its contract on desktop and above the reader on narrow screens. Open **Documents** in the reader to select another contract, or **Scope and technical evidence** to see dependencies and open the existing research tools. When a citation moves focus to the contract, press **Escape** or choose **Back to review** to return. The design supports reduced motion. Receipts from What-if 1.1 still replay against the same evaluator and source version.

The existing 1:38 video shows the earlier Decision Desk. Use this browser walkthrough to see the new simulator. The simulator’s truth-table and integration checks are separate from the frozen retrieval and archived answer results.

The editable [NDA playbook](PLAYBOOK.md) adds separate internal guidance and pins it to new receipts. The bundled example uses the earlier contract-only format.
