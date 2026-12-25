<p align="center"><img src="docs/logo.png" width="104" alt="Otium logo"></p>

<h1 align="center">Otium</h1>

<p align="center">Everything you watch, play, read and hear, in one place on your PC.</p>

<p align="center">
  <a href="https://github.com/otium-library/otium/releases/latest"><b>Download for Windows</b></a>
  &nbsp;&middot;&nbsp; <a href="https://apps.microsoft.com/detail/9P35J2MG8DQH"><b>Microsoft Store</b></a>
  &nbsp;&middot;&nbsp; <a href="CHANGELOG.md">What is new</a>
  &nbsp;&middot;&nbsp; <a href="#privacy">Privacy</a>
  &nbsp;&middot;&nbsp; <a href="#for-developers">For developers</a>
</p>

![The home screen of Otium](docs/home.jpg)

*Otium* (OH-tee-um) is the Roman word for time that is your own.

Your films are on Letterboxd, your series on Simkl, your anime on MyAnimeList, your games on Steam and your music on Spotify. Otium reads
them all, puts them together in one library, and shows what is worth your time next. It is a native Windows app. There is no Otium account,
and your library is a folder on your own computer.

## What it does

- **One library.** Films, series, anime, games, manga, books and music. A title that is on three of your sites appears once, with each site's rating beside it.
- **A real page for every title.** Seasons and episodes with pictures and scores, trailers, screenshots, posters, cast, reviews, where to watch, the rest of the series and what is like it.
- **Notifications, if you want them.** Games given away, sales on your wishlist, new episodes, release days, new albums and more. Off until you switch them on, each kind by itself, quiet at night, never twice.
- **What you did in a game.** Your Steam achievements with the day you got each, how close you are to the next, how rare they are, and what the game itself counted.
- **Search that reaches everything.** Ten catalogues at once, for titles, people, artists and albums. Add anything, whether you have an account somewhere or not.
- **Suggestions with a reason.** Picks from outside your library, based on what you rated, next to what is popular with everybody.
- **Your other sites, up to date.** One page shows what each of them lacks, makes the file for Letterboxd and takes you through IMDb title by title.
- **Something for tonight.** The Lounge shuffles through your plan or through what you do not know yet, by kind, genre and mood, and has three small games: two titles meet, a scene that gets clearer, a song one second at a time.
- **Yours to arrange.** Dark or light, your accent, your own order of sections, and the cover you like best for any title.
- **Opens the right app.** Links to Steam, Spotify and Epic Games go to the app when you have it, and to the web page when you do not.
- **Works without any account.** Say what you like, or just start adding.
- **Light.** About 110 to 200 MB for the window and 50 to 65 MB for the engine behind it while in use. Minimized, the window gives nearly all of its memory back.

| | |
|---|---|
| ![A series with its episodes](docs/series.jpg) | ![How good each episode was](docs/ratings-map.jpg) |
| Every season and episode | How good each episode was |
| ![A film with your rating](docs/film.jpg) | ![An album](docs/album.jpg) |
| A film, and what you thought of it | An album you can listen into |
| ![The shuffle has picked a title](docs/lounge.jpg) | ![The anime section in the light theme](docs/light.jpg) |
| The Lounge, when you cannot decide | The light theme |

## Install

There are two ways, and both are free:

- **Microsoft Store:** get [Otium Library](https://apps.microsoft.com/detail/9P35J2MG8DQH). Microsoft signs it and the Store keeps it up to date, so Windows asks nothing. New versions arrive there later than here.
- **Installer:** the newest version, with a beta channel for those who want it. It is described below.

Choose one of them: each keeps a library of its own.

Download `Otium-Setup-<version>.exe` from the [latest release](https://github.com/otium-library/otium/releases/latest) and run it.

- 64-bit Windows 10 (version 2004 or newer) or Windows 11, about 100 MB of disk space.
- No administrator rights, and nothing else to install first.
- The installer is not signed yet, so Windows may say it does not know the publisher. *More info*, then *Run anyway*, continues. The SHA-256 of every installer is on its release page, if you want to check the file first.

New versions are fetched in the background and put in when you close the app. You can switch that off, or choose beta versions, in **Settings**, **Updates**.

To remove it: Windows Settings, Apps, Otium. Your library stays unless you tick the box that says otherwise.

## Connect your accounts

Press your picture (top right), then **Accounts**. Otium never asks for the password of another site.

| Account | How to connect | What you get |
|---|---|---|
| Simkl | Press *Connect*. simkl.com opens with the code filled in, and you accept | Films, series and anime, with ratings and episodes |
| AniList | Sign in there and accept, or type your name if the list is public | Anime and manga |
| MyAnimeList | Press *Connect* and accept there | Anime and manga |
| IMDb | Press *Get my lists* and export them there. Otium takes the files by itself | Ratings and watchlist |
| Letterboxd | Press *Get my lists* and export your data there. Otium takes the ZIP by itself | Films, ratings, dates, likes, watchlist |
| Steam | Nothing to do: it is read from Steam on this PC | Games, hours, wishlist |
| Epic Games | Nothing to do: it is read from the Epic launcher on this PC | Your games |
| Spotify | One click when Spotify is on this PC, or paste the link to your profile | Public playlists |
| Duolingo | Type your name there | Courses and XP |
| TMDB (optional) | Paste a free key | The whole catalogue in every language, more about people, trailers, and where to watch |

### When you change something in Otium

Everything you add, rate or finish is saved in Otium at once. Where it goes from there depends on what each site allows.

| Site | What happens |
|---|---|
| Simkl | Sent by itself, once you have switched that on |
| AniList, MyAnimeList | Sent by itself, once you have signed in to it from Otium and switched that on |
| Letterboxd | It takes no changes from other apps, but it takes a file. *Update my sites* makes one with everything new and opens the right page |
| IMDb | It takes neither. *Update my sites* goes through what is missing, one page and one click for each title |
| Steam, Epic Games | They accept no such changes from other apps. One button opens the exact page |

*Update my sites* is in the menu under your picture. Sending is **off** for every site until you switch it on for that site. Otium never deletes anything on a site.

## Privacy

- Your library, settings and sign-ins are in `%APPDATA%\Otium` on your computer. There are no accounts at Otium, no statistics and no ads.
- Sign-ins and keys are locked with Windows' own protection. What only you can make (ratings, diary, added titles, settings) has daily copies in `backups`, and a damaged file is repaired from them by itself.
- Online sync is off until you sign in with Google. It then keeps a copy in a hidden folder of your own Google Drive, which only Otium can open. Your sign-ins and keys stay on each PC. If you have no name or picture in Otium yet, it takes those of your Google account.
- Otium talks to the accounts you connect, to public catalogues and their picture servers, and to GitHub to look for a new version. The catalogues receive what you search for or open: a name, a tag or a public number.
- Games are looked up at IGDB through a small service of Otium, because IGDB wants a key that cannot be put in an app. It is sent what you type in the search and the name or number of a game you open, and nothing about you. Its code is in `service/`.
- A trailer is played by YouTube's own player inside the app, only after you press it.

The whole [privacy policy](docs/PRIVACY.md) is one page. The full list of services and licences is in [THIRD-PARTY.md](THIRD-PARTY.md).

## Keys

| | |
|---|---|
| Arrow keys, Enter, Esc | Move, open, go back |
| Ctrl+F | Search |
| 1 to 9 | The sections in the top bar, from the left |
| F11 | Full screen |
| Right click | Add, rate or set a status without opening the title |

A game controller works everywhere as well.

## Good to know

- Spotify's Liked Songs and play counts are private and cannot be read.
- IMDb and Letterboxd change only when you bring in a newer file.
- Some networks filter YouTube. A trailer that is refused there says so and offers the next one.
- Something wrong? `%APPDATA%\Otium\app.log` says what happened. Please leave out anything private when you share it.

## For developers

```
python -m unittest discover -s tests     run the tests (no internet, no real library)
native/Otium/build.ps1                   build the app into native/out/app
python tests/window.py <build> <pics>    open every screen of a debug build in both themes (works on a locked PC)
python native/pack.py                    build the installer into native/out
python native/store.py                   then the Microsoft Store package from the same files
python scripts/sync.py                   update the library from the command line
```

Building needs Windows, Python 3.10 or newer, the .NET 10 SDK and the C++ build tools of Visual Studio. The engine has no dependencies beyond Python itself.

| Where | What |
|---|---|
| `native/Otium` | The window: WinUI 3 and C#, compiled ahead of time. It draws and asks, and stores nothing itself |
| `tracker.py`, `scripts/` | The engine: Python, standard library only. The window starts it hidden and talks to it on `127.0.0.1:8765` |
| `scripts/core.py`, `connectors.py`, `accounts.py` | Reading, merging and connecting accounts |
| `scripts/notices.py` | What is worth telling you, and when |
| `scripts/catalog.py`, `lookup.py`, `episodes.py`, `people.py`, `gamebook.py`, `feats.py` | The public catalogues behind search and pages, and your progress in Steam games |
| `scripts/shelves.py`, `pages.py`, `world.py` | What the screens show, and the suggestions |
| `scripts/fun.py`, `tunes.py`, `covers.py`, `prefs.py` | The Lounge, what artists play, covers of your choice, and your settings |
| `scripts/updates.py`, `native/Setup`, `native/pack.py` | Updates, the installer, and the script that builds it |
| `service/`, `scripts/igdb.py` | Games from IGDB, and the small web service that keeps the keys of IGDB and MyAnimeList out of the app |
| `app/` | The browser version from before 3.0. It still runs on the same engine |

`EH_HOME` moves the data folder, `EH_PORT` the port, and `EH_NO_AUTOSYNC=1` keeps a test copy quiet.

Want to help? [CONTRIBUTING.md](CONTRIBUTING.md) says how.

## Licence

[MIT](LICENSE). This product uses the TMDB API but is not endorsed or certified by TMDB. Titles, covers and pictures belong to their owners.
