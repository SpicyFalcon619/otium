# For an AI assistant working with this app

When the user asks you to update their entertainment library: run `python scripts/sync.py` from the program folder.
It prints one line per service and never stops on one failure. Report the counts, and anything skipped or failed with the reason printed.

Where things are (the user's own files are in their data folder, `EH_HOME` or `%APPDATA%\Otium`, not the program folder):
- `data/library.json`: the merged library. Each item has `ratings` per site on a 10-point scale, `status`, `sources`, `confidence`.
- `data/overrides.json`: the user's own edits (`my_rating`, `notes`, `favorite`, `tags`, `status`). They outweigh site data.
- `data/personal.json`: the diary, the Up next queue, goals, today's picks, and `feedback` (`no` = turned down, `yes` = took it).
- `data/cache/world/<kind>.json`: things the user does not have, refreshed daily by `scripts/world.py`. For "suggest me something", read these, leave out anything in the library or turned down, and give the reason. `data/radar.json`: release dates, unfinished series and free games.
- `data/covers.json` and `data/covers/`: covers the user chose (`scripts/covers.py`) and pictures of their own, addressed as `otium:<file>`. `data/me/`: their profile picture and banner. `data/fun.json`: best scores, winners and what the shuffle picked lately (`scripts/fun.py`). A damaged one of these is put aside as `<name>.damaged.json` (`core.load_side`) and never stops a page.
- `config.json`, part `look`: how the app looks and opens (`scripts/prefs.py`; `Prefs.cs` in the window).
- `config.json`: usernames and keys. `data/secrets/`: sign-in tokens. Never print, copy or commit either.
- `exports/`: files the user supplied. Never edit or delete them.

Rules:
- Unrated does not mean disliked. Hours played do not say whether a game was liked. Low-confidence items are weak signals.
- Anything that writes to one of the user's accounts (`push-simkl --apply`, switching on sending for a site) needs their clear yes first. The preview (`push-simkl` without `--apply`) is always safe.
- The window is `native/Otium` (C#), the engine is `tracker.py` with `scripts/`. Test against a copy: set `EH_HOME`, `EH_CONFIG`, `EH_PORT` and `EH_NO_AUTOSYNC=1`. Never try connecting or sending with the real `config.json`.
- What the sites leave out is looked up by name: `scripts/art.py` (covers) and `scripts/facts.py` (year, kinds, maker), shops first, then Wikipedia. Wikipedia allows 10 questions a minute to a program that does not name itself, so batches go first and searches last. Suggestions and charts without a cover go the same way (`art.shown`, `art.cover`), and so does a page that is opened (`art.one`). Steam's `portrait.png` is made by Steam and counts as no cover.
- A fault in one title is usually a fault in hundreds. `tests/holes.py`, on a copy of a library, counts what is missing on every screen.
- Colours and states: a debug build started with `EH_AUDIT=<folder>` walks through its own screens (`native/Otium/Audit.cs`), puts every control under the mouse, pressed and focused, saves pictures and writes `report.txt` with what cannot be read, does not react, is cut off or overlaps. `EH_AUDIT_ONLY` picks parts, `EH_AUDIT_SIZE` the window size. Run it after any change to how something looks. Buttons take their look from `Body` in `Look.xaml`; never patch the hover colours of a single one.
- A change must show at once on every screen. Whoever changes the library calls `MainWindow.Changed()`, which asks each open screen for `Fresh()`; that reads the engine again and merges the answer into what is on the screen (`Merge.cs`), so nothing is redrawn or moves. A title page shows its guess first (`TitleData.Guess`) and takes only your own fields from later answers (`TitleData.Own`). Never add a screen without `Fresh()`.
- Nothing may scroll a page except the person. When a focused button is removed or greyed out, Windows hands the keyboard to the next thing it finds, and focus scrolls. So: rebuild buttons of a title page inside `TitleView.Hold`, give the keyboard a place before greying a button out, and covers are centred only while somebody moves with the keys (`MainWindow.Walking`). `EH_AUDIT_PARTS=still` and `late` check it; try several window heights.
- The main result of a search (`pages.search`, `fame`): Wikipedia counts no votes, which means unknown, not unpopular. The exact name wins, except against a famous numbered part of the same series.
- The heights of rows are exact (`Shelving` in `Merge.cs`). Windows' own `StackLayout` guesses them, which made pages shake near the end.
- Two more parts of the debug tour check this, on a copy of a library only, because they change it: `EH_AUDIT_ONLY=acts` compares every screen after a change with the same screen opened anew, `EH_AUDIT_ONLY=scroll` turns the wheel to the end of every page and reports whatever jumps. `EH_AUDIT_PARTS` picks parts of them.
- `Shelving` also has to give its rows back when a whole new list comes in (`OnItemsChangedCore`); Windows does not do that for a layout of one's own. The tour compares every row and cover on the screen with the data at its place (`Stale`).
- Two themes: what lies on a picture is white on dark in both and carries `RequestedTheme="Dark"`. Words in the colour of a picture go through `Prefs.On(colour, 4.6)`. The accent on a picture is `Lamp`. Try every new screen in both, and in a window of 900 by 700.
- Epic files apps, gift packs and outfits under games. `shelves.playable` says what may be suggested for tonight.
- `data/sent.json`: what was sent to which site and how it went. What could not be delivered is `waiting`; `accounts.retry_sends` tries it again every ten minutes, only for sites the user switched on.
- `data/outbox.json`: what the user ticked off under "Update my sites" (`scripts/outbox.py`, `SitesView.cs`) and which file for Letterboxd is waiting to be imported. A tick counts until the title changes again or a newer export from that site is read. The watchlist file must never go to `letterboxd.com/import/`: there, everything in it would count as seen.
- In `Look.xaml` a name may stand for one thing only. A style and a colour with the same name made a menu lose its ground the second time it was opened (`tests/test_core.py` checks it). Open menus and drop-downs twice when you look at them.
- Never read passwords, cookies or session tokens, never bypass a login or a CAPTCHA, and never delete anything on a site.

Releasing a version:
0. Rhythm, from 3.3.0 on: new work goes out as a beta first and is used for a few days. A stable version about once a week, with what held up. At once only what crashes, loses data or breaks updating. The Store gets stable versions only, every two to four weeks. The user approves every release.
1. Raise `VERSION`, write its part of `CHANGELOG.md` (the app shows the first lines of it after an update), raise `AGENT` in `scripts/images.py` and `UA` in `scripts/connectors.py`.
2. Run the tests and `tests/holes.py`, then `python native/pack.py`. Look at the packed app itself, not only at a debug build: it is compiled ahead of time and trimmed, so a missing cast shows only there.
3. Make a GitHub release named `v<version>` with the installer attached and its SHA-256 in the notes for people who want to check it (the app itself uses the digest GitHub works out for the file). A beta is a pre-release named like `v3.2.0-beta.1`.
4. `scripts/updates.py` looks for releases of `SpicyFalcon619/otium` without signing in, so installed copies only see them while that repository is public. `OTIUM_FEED` points it at a test feed, `OTIUM_SETUP_ROOT` lets the installer write to a sandbox folder. Try an update with the app started inside its own install folder, as the Start menu does: that is where 3.1.0 and 3.1.1 failed.
5. The Microsoft Store copy (`native/store.py`, texts in `native/store-listing.md`, names in `native/store.json`): the same files with a manifest. The app sees by itself that it runs from a package (`Place.cs`): own folder (`LocalState\Library`), own port 8766, no updater of its own (`OTIUM_STORE` tells the engine). Its first start copies a library from `%APPDATA%\Otium` once. Signing in to AniList and MyAnimeList would need both ports registered as redirects.

Private lists (for example Spotify's play counts and Liked Songs, or a tracker.gg profile) cannot be read through an API. If the user
has a browser connection available and asks, capture them from their own logged-in tab into `data/captures/` and run
`python scripts/sync.py spotify_top` or `python scripts/sync.py riot`. Capture only the user's own numbers.
