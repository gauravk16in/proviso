# Proviso Ask

Ask is the home page of the local Proviso app. Run `python -m proviso_app --demo` and open [Proviso Ask](http://127.0.0.1:8765/). Use the matter menu and ask a question. Numbered citations jump to exact contract text. Open the sources row to browse the exact document references and the clause paths row to inspect verified dependencies. [Ask publisher components and provenance](21ST-PUBLISHER.md)

In the publisher composer, type `@` at the start to browse the current selection, or `/` to find supported questions. The Sources and Actions buttons open the same pickers. Press Down to enter a picker, use arrow keys to move, and press Enter to open a source or fill a question. Escape closes the picker. The release contains [Beautiful UI attribution and component sources](BEAUTIFUL-UI.md).

## Project Atlas

Ask **Can I delete these records now?**. The example uses the 30-day deletion and 365-day retention schedules, a common termination date of January 1, 2027, and a proposed deletion date of January 15, 2027. These are fictional scenario dates. The first answer explains the incompatibility and opens §2.1 and §3.1 in the cited source drawer or side reader.

Ask **What if the retention period has ended?** in the same thread. The result uses January 2, 2028, the first day after the modeled retention period. The earlier contract deadlines, selected documents, party and records remain part of the analysis. The deletion deadline is January 31, 2027. Passing the retention boundary would leave that earlier deadline missed. Both answers remain in the thread for comparison.

Open **Consequences and facts** on a result to correct scope or enter a date, then **Update Atlas facts**. Open **Selected documents** in the workspace menu to select another deletion schedule, or choose **Start from unknown facts**. Missing applicability and timing facts appear as questions. Relative timing is a hypothetical, and Ask does not retrieve the current status of a real contract or matter.

## Consultant NDA

Switch the matter to **Consultant NDA** for its own thread. Ask **Can I disclose source code to a consultant?**, **What does our playbook say?**, or **Compare the NDA revisions**. Use **What-if circumstances** to set the same four three-valued inputs as the earlier simulator. Ask **What if we have written consent?** or **What if we have no written consent?** to model only that fact. Open **Team policy** for internal guidance and **Decision receipt** to export or replay a receipt.

Open **Compare exact wording** for the version diff or **Decision impact** for the modeled decisions affected. Choose **Review workspace** from the workspace menu to access the full Clause Review, What-if, playbook editor, version review, reviewer notes, conflict workflow and evaluation tabs. Chats are kept in the current browser page. Opening Review workspace in a new tab preserves that page’s threads. Receipts are the downloadable decision record.

## Local tools and live graph

Ask supports a fixed set of questions on the bundled illustrative matters, with deterministic rules and first-party typed results. There is no language model in the Ask path. Each card is rendered by an allowlisted renderer. The source reader validates the selected document and revision and highlights the exact source range. Contract and policy text is displayed as text. Ask reads policy and receipt state without adding reviewer notes, editing a playbook or triggering the legacy answer generator.

For live mode, start the local HydraDB with the existing [integration steps](INTEGRATION.md) and launch `python -m proviso_app`. In Ask, open the workspace menu, expand **Selected documents** and choose **Prepare selected sources** for the current matter. This explicit action indexes only the selected illustrative documents through SelfGraph. Then Ask reads the needed typed graph relationships back from HydraDB. Changing the deletion schedule may require preparing that selection too. The offline walkthrough reads the same exact relationship types from the in-memory fixture.

Run `make smoke-ask` with Playwright and Chromium. The test exercises the real Ask entry point on desktop and a 390-pixel viewport, the two-turn Atlas scenario, inline citations, exact highlights and Escape/return focus, collapsed sources and tool rows, the real-request state under reduced motion, the single active publisher composer, read-only policy storage, unsupported prompts, scope rejection, receipt replay, and the independent review entry point. For the live check against the configured local database, use `python -m experiments.smoke_ask --live`. The prior fixture and retrieval reports retain their earlier scope. Historical scripts that open the old landing page can use `PROVISO_DEFAULT_VIEW=review`.

The supported scenarios are the bundled illustrative ones. Review each cited provision and enter your own facts before using a decision receipt as a record.
