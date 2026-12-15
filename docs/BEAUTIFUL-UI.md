# Beautiful UI source and attribution

Proviso Ask 1.5 introduced native DOM and CSS ports of five [Beautiful UI](https://www.beautifului.dev/) components by Shane Levine. The public gallery exposes each source through **View code**, a **Copy** control, and a shadcn registry URL. The registry delivered these files without sign-in. The code is MIT-licensed. See the [upstream license](https://www.beautifului.dev/license) and the [bundled notice](BEAUTIFUL-UI-LICENSE.txt).

| Official component and source | Adapted in Proviso |
| --- | --- |
| [Chat](https://www.beautifului.dev/#chat-composer) · [`ChatComposer.tsx`](https://www.beautifului.dev/r/chat-composer.json) | Thread chips use the pressed-state pattern. Right-aligned question bubbles and a two-part response header render the actual question and matter. The dialogue comes from the existing Ask endpoint, with no scripted delays or replies. |
| [Prompt Bar](https://www.beautifului.dev/#prompt-bar) · [`PromptBar.tsx`](https://www.beautifului.dev/r/prompt-bar.json) | The anchored picker, Arrow/Enter selection, Escape dismissal and bounded textarea growth are ported to the native composer. `@` lists the selected documents and opens the verified reader. `/` fills a supported question for review before sending. Buttons expose both menus on touch devices. |
| [Context Cards](https://www.beautifului.dev/#context-cards) · [`ContextCards.tsx`](https://www.beautifului.dev/r/context-cards.json) | The evidence count badge, titled excerpt and source pill render exact text and revision for the contract evidence. The pill opens that exact range in the existing reader. |
| [Tool Chips](https://www.beautifului.dev/#tool-chips) · [`ToolChips.tsx`](https://www.beautifului.dev/r/tool-chips.json) | The expandable trace, compact linked items and indented detail rows show the verified relation paths. Compact receipt controls export and replay real decision receipts. |
| [Diff Table](https://www.beautifului.dev/#diff-table) · [`DiffTable.tsx`](https://www.beautifului.dev/r/diff-table.json) | The fixed-column table, separated rows and change pills display exact before/after wording. Revision and source links stay attached to each cell. At narrow widths, the before and after cells stack in reading order. The table is read-only. |

This table records the 1.5 ports. Ask 1.6 retains relevant native DOM code in `proviso_app/static/ask.ts`, including the keyboard pickers and revision table. It replaces the 1.5 layout and stylesheet with the [cited conversation design](ASK-DESIGN.md). The ports add no runtime dependencies.

## Registry source fingerprints

These are SHA-256 hashes of the component text in each official registry file’s `files[].content` field.

| Component | SHA-256 |
| --- | --- |
| ChatComposer | `b9f5c7e4243dbbeccc49a6ae890cabb3fa148050172fb3ff18da2e99ede05b28` |
| PromptBar | `21eaf25ff407e21151051934af8757c0235faf8108cf0d5b38fbb38473e6baae` |
| ContextCards | `b8e81bf3a29e2a545cd813c1b41a2cd53846f204c1f89f6e3a9c86d4f1811aff` |
| ToolChips | `b1aeed407f3e86aa66ea6c560fb285b728d7aa1a7fd4ede46bd717c80259f589` |
| DiffTable | `40a480909aa2fdf16725cd59a4c0032b638a162084d6be190fce7d801d935397` |
