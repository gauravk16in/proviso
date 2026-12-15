# Proviso Ask 1.6 design and sources

This page records the 1.6 design. The next release uses the [original publisher components](21ST-PUBLISHER.md).

Ask 1.6 uses a centered, single-column conversation, a compact matter menu and a floating composer. Answers interleave numbered links with the clauses they cite. Each link opens a reader scoped to the selected matter, validates the revision and exact range, then returns focus to the same link on close. The source list gives excerpts and document chips. The graph paths, What-if inputs, policy and receipts are available as inline disclosures. The composer’s document chip opens the current matter’s sources without changing the question or its scope.

The layout and status indicator are original HTML, TypeScript and CSS informed by the five supplied 21st gallery screenshots and the public previews below. The 21st pages show component demonstrations and make full component source available through an account. No 21st source, demo data, images or dependency are bundled. Retained Beautiful UI code from the 1.5 release stays covered by its [attribution and bundled MIT notice](BEAUTIFUL-UI.md).

| Reference | How it informed Ask |
| --- | --- |
| [Cited Answer AI Chat Input with Sources](https://preview.21st.dev/@dhxwhy/components/cited-answer-chat-input) | The light composition, right-aligned questions, inline citation numbers, collapsed source list and floating follow-up composer. |
| [Context Cards](https://21st.dev/@shehryarali8709/components/context-cards) | Source cards pair a meaningful exact excerpt with a document and section chip. |
| [AI Orb](https://preview.21st.dev/@konsstepnov/components/ai-orb) | A small dotted indicator is visible while a real Ask request is pending. Reduced-motion preferences keep the dots still. |
| Attachment-bar and compact tool-row examples in the supplied gallery screenshots | A scope chip is attached to the composer and clause paths sit behind one short disclosure. |
| [Interactive LLM Token & Context Window Visualizer](https://21st.dev/@themeocean/components/interactive-llm-token-context-window-visualizer) | This is a separate telemetry reference. Ask uses local deterministic rules and renders no token or cost estimates. |

Use `make smoke-ask` to verify the default route in desktop and 390 px Chromium. The smoke test observes a real request in flight, checks reduced motion, opens an inline citation and a source card, exercises keyboard return and same-matter follow-ups, verifies cross-matter source rejection, and checks receipt replay. This release keeps the existing rule evaluators and retrieval results.
