# Microsoft Store listing

What goes into Partner Center, field by field. Keep it true to the version that is submitted.

**Category:** Entertainment. **Price:** free. **Markets:** all. **Website:** https://github.com/SpicyFalcon619/otium
**Privacy policy:** https://github.com/SpicyFalcon619/otium/blob/main/docs/PRIVACY.md
**Support:** https://github.com/SpicyFalcon619/otium/issues

## Description

Your films are on one site, your series on another, your games on Steam and your music on Spotify. Otium puts them together in one library, and shows what is worth your time next.

Otium is the Roman word for time that is your own. It is a native Windows app: there is no Otium account, no advertising and no tracking, and your library is a folder on your own PC.

ONE LIBRARY
Films, series, anime, games, manga, books and music. A title that is on three of your sites appears once, with each site's rating beside it.

A REAL PAGE FOR EVERY TITLE
Seasons and episodes with pictures and scores, a map of how good each episode was, cast, trailers, screenshots, reviews, and what is like it. Games have the scores of critics and players, how long they take, and the achievements you got on Steam.

FROM EVERYWHERE
Browse films and series in 34 languages, with those of where you live first.

SOMETHING FOR TONIGHT
In the Lounge, Shuffle picks from your plan, or something you do not know yet, by genre and by mood. "This or that", "Guess it" and "Guess the song" are three small games with your own titles or new ones.

TOLD IN TIME, IF YOU WANT
A free game, a new episode, a price that dropped, a film that comes out. Notifications are off until you switch them on, and you choose the kinds.

YOURS TO ARRANGE
Dark or light, your accent colour, your own order of sections, and the cover you like best for any title.

CONNECT WHAT YOU USE, OR NOTHING AT ALL
Simkl, AniList and MyAnimeList connect with one click: you accept on their page, and your lists are there. Steam, Epic Games, Spotify and Duolingo connect directly. IMDb and Letterboxd come in through the file those sites let you download, which Otium takes from your Downloads folder by itself. Otium never asks for the password of another site, and nothing is sent to a site unless you switch that on. Without any account, just search and add.

THE SAME ON ALL YOUR PCS, IF YOU WANT
Online sync keeps a copy in a hidden folder of your own Google Drive, and your library is the same on every PC you sign in on. It is off until you switch it on.

Otium is free and open source. It is not affiliated with, or endorsed by, any of the services named here. This product uses the TMDB API but is not endorsed or certified by TMDB.

## What's new in this version (at most 1,500 characters)

The biggest update so far.

- The first evening shows every story once. It listed the same series season after season.
- AniList and MyAnimeList connect with one click, private lists too.
- Films and series in 34 languages, those of where you live first.
- Full pages for console games, old games and games still to come, with scores, trailers and how long they take.
- Cast, facts and scores on the page of every film.
- The Lounge: Shuffle by genre, "This or that", and guessing games that wait for you.
- Your Steam achievements and progress on the page of a game.
- Notifications about free games, new episodes, releases and price drops. Off until you switch them on.
- Online sync through your own Google Drive. Off until you switch it on.
- Update my sites: see what each of your sites does not have yet.
- A new light theme: pictures in full colour that melt into a light page. The menu under your picture has its background back.
- A damaged file repairs itself from a copy, and your sign-ins are locked with Windows' own protection.

## Pictures

In `native/out/store-pictures-3.5.1`, made with a debug build on a made-up library: `EH_AUDIT_ONLY=shop`, `EH_AUDIT_SIZE=1507x875` (the Store wants PNG, at least 1366 by 768, at most ten).

## Short description

Your films, series, anime, games, books and music in one library, kept on your PC. No account, no ads.

## Product features

- One library for films, series, anime, games, manga, books and music
- Full pages with episodes, trailers, reviews and similar titles
- Suggestions based on what you rated, each with its reason
- Films and series in 34 languages
- Shuffle and three small games for when you cannot decide
- Notifications about free games, new episodes and releases, if you want them
- Online sync through your own Google Drive, if you want it
- Light and dark theme, your own accent, covers and section order
- Works with a mouse, the keyboard or a game controller
- Your library stays on your PC

## Search terms (at most seven)

watchlist, movie tracker, tv tracker, anime list, game library, media library, episode tracker

## Why runFullTrust is needed

Otium is a desktop app (WinUI 3, Win32). It starts its own helper process, included in the package, which reads the lists the user connects and keeps the library, and which only this app talks to on 127.0.0.1. When the user presses the button for it, it takes the list they just downloaded from IMDb or Letterboxd out of the Downloads folder. It also reads which games Steam and Epic Games have installed on this PC, to show them in the library. It needs no administrator rights, installs no service or driver and changes no system settings.

## Notes for the testers

No account is needed. Start Otium, choose a few titles you like (or skip), and every section works. To try a connection without an account of your own: your picture (top right), Accounts, Duolingo, and type any public Duolingo name. Notifications and online sync are off until they are switched on in Settings; online sync needs a Google account.

## Age rating questionnaire: the facts

- An app that keeps lists and shows information; not a game, no violence, sexual content, gambling or drugs made by the app itself.
- It shows posters, descriptions and trailers of published films, series and games from public catalogues, some of them for adults. Titles marked as adult are left out of charts, suggestions and searches where the catalogue marks them.
- Trailers play in YouTube's own player. No chat, no content shared between users, no location, no purchases.
- Internet access: yes. Personal information shared with third parties: only what the user chooses to send to a site they connected, and, if they switch on online sync, a copy of their library in their own Google Drive.
