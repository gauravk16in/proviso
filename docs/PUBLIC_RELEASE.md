# Proviso public release preparation

## Candidate scope

The tested candidate is a local NDA evidence workspace. The app supports revision-linked citations, one NDA paired with one amendment, local reviewer accounts and sharing, versioned decisions, and downloadable reports. Start from the [setup guide](../README.md), [pilot runbook](PILOT.md), and [retrieval evidence](../evaluation/README.md).

The archive supports local use. A hosted rollout requires a separate deployment design covering TLS, account recovery, central logging, and tested backup handling. Confirm the intended release audience and access model with the project owner before publishing.

## Publisher verification

| Component | Publisher terms verified | Notice supplied |
| --- | --- | --- |
| DHxWhy Cited Answer AI Chat Input with Sources | The original 21st listing names DHxWhy and identifies the MIT License. [Publisher listing](https://21st.dev/@dhxwhy/components/cited-answer-chat-input) | [DHXWHY-LICENSE.txt](../frontend/publisher/DHXWHY-LICENSE.txt) |
| Kokonut AI Tool Calls | The component's publisher and project license identify MIT. [Component](https://kokonutui.com/docs/ai/ai-tool-calls) · [Publisher terms](https://kokonutui.com/terms) · [License](https://github.com/kokonut-labs/kokonutui/blob/main/LICENSE) | [KOKONUT-LICENSE.txt](../frontend/publisher/KOKONUT-LICENSE.txt) |
| Frontend dependencies | Packaged license notices and the bundle's linked third-party notices accompany the code. | [THIRD-PARTY-NOTICES.txt](../frontend/THIRD-PARTY-NOTICES.txt) |

Keep the publisher and dependency notices with the distributed code and assets. The project owner selects terms for distributing Proviso's own code. The current checkpoint includes publisher notices and does not assign a first-party distribution license.

## Release sequence

1. Run the human sessions described in the pilot guide. Triage missed qualifiers, invalid citations, cross-matter access concerns, and report usability. Record decisions and close release-critical findings against reproducible cases.
2. Once the pilot findings are resolved, verify the intended distribution license and setup on a fresh extraction. Preserve bundled notices, benchmark scope, and data-handling guidance. Confirm the archive excludes live SQLite databases, reports, credentials, and private documents.
3. Put together release notes covering file types, revision boundaries, citation behavior, account permissions, and deletion. Obtain authorization for the selected release destination and publish the reviewed archive.
