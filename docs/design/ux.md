# Frolls UX, onboarding and polish (final spec)

This is the final spec for council area D. It merges member 1's research (`council-D1.md`) with member 2's audit of the code (`council-D2.md`). Almost everything here is client-only. Colours still come only from `theme.ts`; z-index and size tokens live in `app.css`.

## 1. Keyboard core (must: bug fixes)

- **`lib/util/keys.ts`** provides two helpers, and all the window key listeners use them:
  - `isTyping(e)`: true in an input, textarea, select or contenteditable, and inside `[role=dialog]`.
  - `isActivation(e)`: true for Enter/Space on a button or link.
- **`lib/state/ui.svelte.ts`** is a client-only `ui` singleton holding `modalDepth`, the dialog stack, the sidebar tab and sub-tab, and `trackerOpen`. Engine keys are ignored while `modalDepth > 0`.
- **Fixed:**
  - Backspace or Delete with a dialog open no longer deletes the selected tokens.
  - Keys typed in a select no longer switch tools.
  - Shift+D in the prompt tray no longer also selects the draw tool: the tray handles keys in the capture phase and stops propagation.
  - Enter on a focused button no longer also rolls the pending save.

## 2. Shared Dialog, confirm and ask (must)

- **`ui/Dialog.svelte`**
  - Props: `title`, `size` (sm/md/lg/xl), `onClose`, `closeOnBackdrop`.
  - Behaviour:
    - It focuses its first field and traps Tab inside it.
    - Escape closes only the top dialog.
    - On close it gives focus back to the element that opened it.
    - It sets `role="dialog"` and `aria-modal`.
  - Dialogs stack on a z-index scale (`--z-hud`, `--z-overlay`, `--z-flyout`, `--z-menu`, `--z-dialog`, `--z-toast`).
- **`ui.confirm()` / `ui.ask()`**, shown by `ConfirmHost.svelte`, replace the 8 native `prompt` and `confirm` calls. The native ones are unstyled and freeze the socket while open.
- **Migration:**
  - First: RollRequest, Award, Handout, Effect, Query and Pin.
  - Then: the token editor and the token stamp.
  - Last: the sheet and the wizard, because they have their own keys.

## 3. Feedback (must)

- **`store.toast(text, kind)`** takes a kind: `info`, `success` or `error`.
  - Server errors show as `error` for 6 s, notices as `info`.
  - Identical toasts merge into one with ×N, and a click dismisses a toast.
  - Toasts sit at the top right of the map, never over a dialog.
- **`ModeBanner.svelte`** is a persistent pill at the top centre of the map. It is derived from state (targeting, placing an encounter, the pin tool, a fog polygon in progress) and lists the keys of that mode with clickable chips. It replaces toasts like "Click the target token".
- **Empty states:** a shared `.empty` style. For players they say what to wait for, for example "Waiting for the GM to start combat."

## 4. One command list: `?` overlay and Ctrl+K palette (must / should)

- **`lib/commands.ts`** registers every action once: `{id, label, group, keys?, when?, run}`. Toolbar tooltips read `keys` from it.
- **`ShortcutsOverlay.svelte`** opens with `?`. It lists the commands by group, plus the mouse gestures (Space, Alt, holding to ping, the 1-9 action slots, A/D/C while targeting).
- **`CommandPalette.svelte`** opens with Ctrl+K.
  - Fuzzy filter, the last 5 commands used, and only the commands allowed for your role.
  - Typing a character name opens its sheet. `m goblin` searches the compendium.
  - A dice expression or a `/command` goes straight to chat.

## 5. Sidebar and top bar (must)

- **GM tabs (6):**
  1. 💬 Chat
  2. 📖 Journal
  3. 📚 Compendium
  4. 🧰 Tools: Macros · Tables & decks · Art
  5. 🛡 Table: Party · Encounter · Checklist
  6. ⚙ Settings: Me · Game rules · Players · Page · History
- **Player tabs (5):** Chat · Journal · Compendium · Tools · Settings.
- Every tab has a small text label under its icon. `Alt+1…6` switch tabs, and `G` still toggles the Table tab.
- **Top bar:**
  - The ⚔ Turn Order button.
  - A coloured dot per online player.
  - The Leave button moves to Settings › Me and asks for confirmation.
- **Turn Order** no longer opens by itself for players: the initiative ribbon is their view.

## 6. Credits (must, legal)

- `Credits.svelte` opens from Settings › Me, from the join screen and from the palette. It shows:
  - the verbatim SRD 5.2 CC-BY-4.0 attribution, with its URLs and a note that the data was reformatted;
  - Open5e;
  - the "5e compatible, not affiliated with Wizards of the Coast" disclaimer;
  - the open-source licences;
  - the app version.
- The compendium footer gets a "Credits" link.

## 7. Join flow (must)

- **"Continue as ● Aria (Player)".** The last identity is kept in `localStorage`, so closing the tab no longer turns the user into a new player.
- **Rejoin as an existing player.** `GET /api/players` lists the offline players as chips; picking one reuses that player's id, so their "Played by", macros, hands and art library come back. A GM who is already online is shown on the join screen, to avoid two GMs.
- **Claim a character.** A player without a character sees the unassigned PCs in the Journal and can claim one (`char.claim`, option `player_claim`, default on), or create one with the wizard.

## 8. Turn cues (must)

- **When your turn starts:**
  - the browser tab title becomes "● Your turn – Frolls";
  - an optional soft chime plays (⚙, default off);
  - the "Your turn" banner shows (it already exists).
- **One turn earlier,** a mint "You're up next" chip appears on the ribbon.

## 9. GM checklist (should)

- **"Get your table ready"** is the third view of 🛡 Table. Its steps are derived from live state, so nothing is ticked by hand:
  1. a map on the page;
  2. the page settings checked;
  3. every player has a character;
  4. an encounter saved;
  5. a combat started once;
  6. the game rules looked at.
- Steps 2, 5 and 6 are kept as flags in the GM's `players.settings.onboarding`. The checklist can be hidden.

## 10. Later

- The sample scene.
- Readability settings: UI scale, reduce glow, compact chat, chat filters.
- The session recap and "What's new".
- Coach marks for the first minute.

## 11. Implementation order (one commit each, with e2e checks)

1. Keyboard core.
2. Dialog, confirm/ask and the z-index scale, migrating the dialogs.
3. Toast kinds and ModeBanner.
4. The `ui` store, the command list and the `?` overlay.
5. Sidebar and top bar.
6. Ctrl+K palette.
7. Credits.
8. Join flow and claiming a character.
9. Turn cues.
10. GM checklist.

## 12. Discarded

- Guided tour.
- Key remapping.
- Floating or draggable panels.
- Third-party palette or focus-trap libraries.
- Light theme.
