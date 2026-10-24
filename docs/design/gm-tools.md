# Frolls GM tools (final spec)

This is the final spec for council area C. It merges member 1's game design proposal (`council-C1.md`) with member 2's UX and architecture review (`council-C2.md`). Every tool reuses an existing pipeline: `@captured` actions and merge undo, cards with pending rows plus `PromptTray`, the journal visibility filters, `item.add`, `compendium.place`, and `option_or`. Every tool is keyed on `player_id`, never on names, so accounts can be wired in later without changes.

---

## 1. UI: one GM tab

- **One new GM-only sidebar tab, 🛡 "Table"** (`GmPanel.svelte`), with two sub-views: **Party** and **Encounter**. A **Reference** sub-view comes later. The last sub-view is remembered in `localStorage`, wrapped in try/catch.
- **Keyboard:** `G` opens the tab (or returns to the previous one). `Shift+G` with tokens selected opens *Request roll* for them.
- **Handouts live in 📖 Journal**, next to characters. **Now showing** is an overlay. Players get no new tab.

## 2. Party overview (must, S)

- **Rows:** one per non-archived character with a `player_id`. Each row shows:
  - avatar, name, level, and the player's colour and online dot;
  - an HP bar (with temp HP);
  - AC, speed, and passive Perception / Insight / Investigation;
  - spell save DC and slot pips;
  - Heroic Inspiration;
  - XP to the next level;
  - conditions and effects (with a concentration ring) from the first token that represents the character on the GM's page. The cell is greyed out when there is no token.
- **Interactions:** sortable columns. Click a row to select it and pan to its token. Double-click opens the sheet. Ctrl/Shift-click multi-selects.
- **Footer** (acts on the selected rows, or on every PC when none are selected): *Request roll*, *Award*, *Short rest*, *Long rest*.
- **Server change:** `derive()` adds `passive_insight`, `passive_investigation` and `xp_next`. Everything else is a client `$derived`.

## 3. Roll requests: group, GM-only and blind checks (must, M)

- **Message:** `check.request {token_ids, roll: skill|check|save, key, dc?, mode: public|gm|blind}`. It is `@captured`, with no undo, because it changes nothing.
- **Card:** the card has `kind: "check"` and one row per token.
  - In `blind` mode, and for monsters and offline players, the server rolls at once.
  - Other rows stay pending when `players_roll` is on, and the player rolls from the `PromptTray` chip ("Stealth check, DC 12").
  - `combat.roll` and `combat.roll_rest` resolve the rows. `_roll_pending` branches on the card kind.
  - One shared helper, `_test_roll(sheet, token, kind, key, mode)`, is used by both `sheet.roll` and the checks. It applies conditions, effects and exhaustion.
- **Redaction by mode:**
  - `public`: everyone sees everything.
  - `gm`: a player sees only their own row. Other rows show ✓/✗ only.
  - `blind`: players never receive the card (`gm_only`). The player gets a toast saying "The GM rolled a Perception check for you".
- **Group verdict:** SRD 5.2 "Group checks": with a DC, the group succeeds if at least half the members succeed. Option `group_check_rule` (`half` default / `all` / `none`).
- **Option `secret_skills`:** these skills default to blind in the request dialog. Default: Perception and Insight. Stored as a text list.
- **Passive button** in the dialog: fills the rows from passive scores without rolling. Only for Perception, Insight and Investigation.

## 4. Awards: XP, milestones, coins and items (should, S/M)

- **Option `advancement`:**
  - `free` (default, the current behaviour);
  - `xp`: Level up is allowed when `sheet.xp >= XP_TABLE[level]`;
  - `milestone`: Level up is allowed when the GM has granted a level.
  - The GM always bypasses the gate.
- **Sheet:** `levels_granted: int = 0`. Level up uses one grant inside the same commit.
- **Message:** `party.award {character_ids, xp, xp_split: each|split, levels, coins {cp..pp}, items [{character_id, ref|item, qty}], reason}`.
  - One `@captured("party.award", undoable=True)` sets every sheet.
  - The coin split is even, and the remainder goes to the first character.
  - It posts one chat card listing who got what. One undo reverts it all.
  - Items reuse an extracted `_add_item` core from `item.add`.
- **UX:**
  - The *Award* dialog in the Party footer has XP (each / split), "+1 level", coins, and items (compendium search; each item is assigned to a character).
  - The *Combat over* card gets an **Award XP** button (`!award <total>`) that opens the dialog prefilled.
  - The sheet's Level up button glows when it is allowed. When it is not, it is disabled with a tooltip.
- **Later:** the party stash.

## 5. Encounter builder with staged reveal (should, M)

- **Budget:** `ENCOUNTER_BUDGET` in `rules5e/data.py` (SRD 5.2 XP Budget per Character: Low / Moderate / High by level, no multipliers). Monster XP comes from the CR.
- **UX** (Encounter view):
  - The party line comes from the Party rows (each character can be toggled out) and can be edited.
  - Three budget bars fill as monsters are added.
  - Monsters come from an inline compendium search (homebrew included) and get count steppers.
  - A warning appears when a monster's CR is above the party level.
  - Encounters can be named and saved.
- **Place:** click "Place", then click a cell on the map. The tokens are laid out in a spiral around that cell and snapped. They go on the GM layer by default (hidden), so this is one `obj.create` event and one undo.
- **Reveal:** moves the placed tokens to the objects layer. With the option `encounter_reveal_starts_combat` (default on), it also starts combat with those tokens and the PCs on the page.
- **Data:** saved drafts live in `games.settings.encounters` as `[{id, name, monsters: [[key, count]], token_ids}]`. They are written by the GM only, through `encounter.save/delete/place/reveal`.
- **Filtering:** the new `GM_ONLY_SETTINGS` filter in `_game_for` strips `encounters` for players, with a test.

## 6. Handouts and journal view permissions (must, M–L)

- **Table `handouts`** (migration): `id, game_id, folder_id, name, image, text, gm_notes, shared_with JSONB, archived, sort_order, created_at`. `shared_with` holds player ids or `"all"`.
- **Characters** get `shared_with` too. A viewer who is not the controller gets the character read-only, without GM notes. `_sees_character` = GM, or `player_id` matches, or the viewer is in `shared_with`.
- **Messages:** `handout.create/update/delete` (GM only), sent out with `journal.upsert {handouts}` / `journal.removed {handout_ids}`. Unsharing removes the handout from that player. These messages are logged, but cannot be undone (like the journal).
- **UX:**
  - Handouts appear in 📖 with a 📜 icon under the same folders.
  - The editor has a Share row of player chips plus an "All" chip.
  - The text uses the bio editor's `[Name]` links.
  - Players see a "Shared with you" section with an unread dot (`localStorage`).

## 7. Show to players (must, S)

- **Message:** `show.set {image?, handout_id?, title?, to?: [player_id]}`. When `to` is missing, it goes to all players. `show.clear` closes it for everyone.
- **State:** kept in server memory (`self.showing`). It is sent only to the recipients, re-sent on `welcome` and resume, and logged as an event.
- **UX:**
  - **Show to players** is in the right-click menu of an image token, an art library item and a handout. `Shift+Z` on a selected image token shows it to everyone.
  - Players get a centred lightbox (zoomable image, text below, a ✕ that closes it locally).
  - The GM sees a "Showing: X · Close for all" pill.
- **Option `show_adds_to_journal`** (default off): showing a handout also shares it.

## 8. Session tools (should, S)

- **Pause:** `game.pause {paused}`, GM-only. Players see "Game paused" over the map, and the server refuses their token moves while the game is paused. Shortcut `Ctrl+Shift+P`.
- **Party rest:** the Party footer runs `sheet.rest` for the chosen PCs (short or long).

## 9. Later

- Rules reference (Ctrl+K palette over the compendium plus an SRD 5.2 rules glossary).
- Party stash.
- Read-only character sharing for more players in the UI (the data model comes with step 6).

## 10. Implementation order (one commit each, pytest + e2e)

1. 🛡 tab shell + Party overview + `derive` passives / `xp_next` + party rest.
2. `_test_roll` extraction, `check.request`, check cards and redaction by mode, tray labels.
3. `advancement` + `party.award` (XP, levels, coins, items) + Level up gate + *Award XP* on Combat over.
4. `GM_ONLY_SETTINGS` + encounter budget + builder + place/reveal.
5. Handouts + `shared_with`.
6. Show to players.
7. Pause.

## 11. Discarded

- **One tab per tool:** clutters the sidebar.
- **Static GM screen, generators, calendar, item piles and merchants:** not needed for the MVP.
- **Encounter difficulty shown to players:** spoils the fight.
- **Player edit rights on handouts:** this is Roll20's "can edit" mess.
- **Automatic passive reveals:** they need vision, which is postponed.
