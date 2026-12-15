# Publisher components in Proviso Ask 1.7

| Screenshot | Publisher listing | State in 1.7 |
| --- | --- | --- |
| `16316.png` | [Cited Answer AI Chat Input with Sources · DHxWhy](https://21st.dev/@dhxwhy/components/cited-answer-chat-input) | Mounted at the default Ask route. The exact visible `Component.tsx` was recovered from the already-unlocked publisher pane. |
| `16319.png` hotel reply | [AI Tool Calls · Kokonut UI](https://21st.dev/@kokonutd/components/kokonut-ai-tool-calls) | Mounted for completed Atlas schedule verifications. The original component comes from the [author's public registry](https://kokonutui.com/r/ai-tool-calls.json). |
| `16315.png` | [Interactive LLM Token & Context Window Visualizer](https://21st.dev/@themeocean/components/interactive-llm-token-context-window-visualizer) | Publisher source pending. |
| `16317.png` | [Context Cards](https://21st.dev/@shehryarali8709/components/context-cards) | Publisher source pending. |
| `16318.png` | [AI Chat Composer](https://21st.dev/@emiralbayrak038/components/chat-composer) | Publisher source pending. The displayed composer in this release is part of DHxWhy's cited-chat component. |
| `16319.png` upper preview | [AI Orb](https://21st.dev/@osagi/components/ai-orb) | Publisher source pending. |

The verified files and notices live in `frontend/publisher/`. `Component.tsx` is 15,935 characters and has SHA-256 `ac9cd8a6eaeb2daaf20361fc6e464604505d04f3459cd795469c26167aae119b`. `ai-tool-calls.tsx` has SHA-256 `e7c3a463721285df5f00f1f5314eb0f65df076f67410fb001665d184363f3d2a`. Both files are unmodified publisher source. Runtime dependency licenses are in `frontend/THIRD-PARTY-NOTICES.txt`. The current 21st component-view allowance was already used and no other 21st code views, Copy prompts or design.md files were obtained for this release.

The mount passes Proviso questions, typed results, exact citations, and actual request states through the cited-chat component's props. Its source-click callback opens the existing validated clause reader and returns keyboard focus to the original source control. Each turn uses the publisher transcript. The host hides composer forms on archived turns so the thread has one active follow-up editor. Atlas graph work appears as completed Kokonut calls with actual dependency counts. The mount supplies no demo timings or tool data.

The ZIP contains compiled browser assets for local use. Rebuild with `npm --prefix frontend ci` and `npm --prefix frontend run build`. The React mount is confined to Ask. Existing Review workspace, contract outcomes, fixture corpus and benchmark files retain their earlier scope. Verify the default entry using `make smoke-ask` with Playwright and Chromium.
