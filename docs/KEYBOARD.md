# Using MiniWireshark with the keyboard only

Everything in MiniWireshark can be reached without a mouse. This page is the short walkthrough; the full key table is in the [User guide](USER-GUIDE.md#keyboard-shortcuts).

## Start here

| Keys | What it does |
|---|---|
| `Ctrl+K` | Opens the "go to anything" box. Type a word to find a tab, a setting or an action; `Enter` runs it. |
| `Shift+F1` | Lists every key, so you do not have to remember them. |
| `F6` / `Shift+F6` | Moves to the next or previous part of the window: search, tabs, filter, table, inspector and status. |
| `F7` | Goes straight to the table. |
| `Ctrl+,` | Opens Settings (new in 6.0). |

## What the `Ctrl+K` box understands

- A plain word finds tabs, settings pages and actions. It ignores accents and ranks whole words first.
- `:123` jumps to packet 123.
- `ip:…` or `/…` sets a filter. `>` lists commands, `@` devices and websites, `?` help. `Tab` changes the group of results.
- What you used lately is remembered on this computer only, and it never keeps device or website names.

## Moving around

1. From the search box, `Tab` reaches the first control of a tab in about six presses: one stop for the tabs, one for the sub-views and one for the toolbar. Inside each stop the arrow keys move along, and `Left` / `Right` / `Home` / `End` work on the tabs and sub-views.
2. `Ctrl+Tab` and `Ctrl+Shift+Tab` change tab. `Ctrl+1` … `Ctrl+4` change tab group.
6. With **UX: Modern** (Settings → Appearance), the views are a list at the left instead of tabs in a row. The list is the same single stop: `Up` / `Down` / `Home` / `End` move along it and show each view, `Enter` or `Space` shows the one with the focus, and every other key above works the same. With Modern looks, the views follow the style: a bar along the top (Sleek, Signal / Voltage, Atlas, Scope, Fiber, Blueprint, Studio), a terminal line (Phosphor) or a tmux line above the status bar (Root), where `Left` / `Right` / `Home` / `End` move along it; Swiss keeps the list at the left. A bar that does not fit the window in one row (for example at 1024 pixels wide) becomes the list at the left. It is the same single stop, and `F6`, `Ctrl+1`..`Ctrl+4`, `Ctrl+Tab`, `Alt+Left` / `Alt+Right` work the same.
3. In a table, `Enter` opens the selected row, `Home` / `End` jump to the first or last row, and `Ctrl+A` selects all rows.
4. The `Menu` key or `Shift+F10` opens the selected row's menu. `Alt+Down` opens the column menu. To sort, press `Shift+Left` or `Shift+Right` to pick a column, then `Shift+Enter`.
5. The Inspector, Help and detail text can be focused and scrolled with the keys. `Ctrl+Shift+arrows` move a divider.

## Changing keys

Every shortcut can be changed in **Settings → Keyboard Shortcuts**. Settings refuses a key that Tk's text boxes or the window already use, so a change cannot break typing.

## How this is checked, and what is not

The GUI test (`python miniwireshark.py --gui-test`) presses these keys in a real window and checks where the focus lands, including a step that follows the `Tab` order across the Dashboard cards. Continuous integration runs it on Linux and Windows; see [Trust](TRUST.md). The focus ring on drop-down lists, number boxes and Dashboard cards is checked too.

What it does not prove: it has not been tested with a screen reader. If something in the keyboard path is missing or out of order, [open an issue](https://github.com/darkckillerc4/MiniWireshark/issues).
