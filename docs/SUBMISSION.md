# Submission draft

Proviso Decision Desk helps commercial legal teams check a proposed disclosure before sending information outside the company. Enter an action and review the governing wording, safeguards and exceptions alongside the original contract. In the illustrative NDA, §2.2 permits consultant disclosure subject to safeguards. Section 5.1 requires the discloser’s prior written consent for source code. Each citation opens the exact wording, including the consent exception within the clause.

Proviso builds a typed contract graph with SelfGraph, stores it in HydraDB, and follows clause dependencies when retrieving evidence. The downloadable build includes a no-key walkthrough and live launch instructions. A browser check exercised the live graph against the public Common Paper NDA. The offline demo recording shows the separate local walkthrough.

On a grouped holdout from the public ContractNLI training partition, adding typed graph features to the matched text ranker improved evidence recall@5 from **93.6852% to 94.3449%** (paired 95% gain interval **+0.168 to +1.208 percentage points**). The holdout included **106 NDAs and 1,802 queries**, with recall measured over the 1,114 evidence-bearing queries. The historical 80-question official-test answer sample tied at 77.50% across three arms. A separate eight-case development audit recovered both rule and qualification on 8/8 text-only and 7/8 graph cases. See [Holdout protocol](HOLDOUT_REVIEW.md), [Product verification and development audit](PRODUCT_REVIEW.md), and [Historical benchmark](BENCHMARK.md).

The What-if simulator lets reviewers change four circumstances on the illustrative NDA and see the conditions and consequences change. Each result cites the exact source and can be exported to a replayable decision receipt. The simulator has its own browser acceptance checks. The retrieval benchmark and its reported results are separate. [What-if scope and verification](WHAT_IF.md)

The Matter review workspace compares two illustrative NDA revisions, stores opt-in notes on exact clauses, and checks whether two selected schedules impose incompatible deletion and retention periods. The conflict result cites both source obligations and their typed scope and exception links. These workflows are covered by functional browser checks on the bundled matters. [Matter review scope and reproduction](MATTER_REVIEW.md)

Proviso Ask brings the illustrated matters into one local conversation. Try the Atlas deletion question, open both schedules at their original clauses, then ask what changes after the retention period. The thread keeps the same facts and models just the earlier or later deletion date. The NDA What-if, team policy, receipt, and version comparison are available as inline cards. [Ask workflow and scope](ASK.md)

## Materials

| Material | Location |
| --- | --- |
| Source package and quick start | `README.md` |
| Technical architecture and live trace verification | `docs/INTEGRATION.md` and `docs/PRODUCT_REVIEW.md` |
| Reproducible retrieval evidence | `make eval-holdout` and `make eval-clause-pairs` |
| Pilot plan | `docs/GO_TO_MARKET.md` |
| Product demonstration | 1:38 MP4 delivered separately, recorded on the earlier offline build |

The stated deadline was December 15, 2026 at 9:00 a.m. IST. The public registration page refers to Discord. Confirm the organizer’s submission form and attachment fields before sending. [Event page](https://luma.com/hlswhrnt)
