# Privacy policy for Otium

Last changed: 24 December 2026 (from version 3.5.0). This applies to Otium for Windows, both from the Microsoft Store and from the installer on GitHub.

## In short

Otium has no account of its own, and your library is not on any server of ours. Its developer receives nothing about you: not who you are, no lists, no usage statistics, no crash reports. One small web service of Otium looks up games; what it is sent is described below. There are no advertisements and no trackers.

## What Otium keeps, and where

Your library, ratings, notes, settings, profile picture and saved covers are files in a folder on your own PC. **Settings**, **Your data and about**, **Open** shows it.

If you connect a site that uses a sign-in, the permission it gives (a token) is saved in the same folder, locked with Windows' own protection, and so are the keys you enter. Only programs that run under your Windows account on this PC can open them; a copy of the file is of no use on another PC or to another account. Otium never asks for or stores the password of another site. **Settings**, **Accounts** disconnects a site and removes its token.

Some sites only let you download your lists as a file. When you press **Get my lists** for one of them, Otium watches your Downloads folder for up to 15 minutes, takes a copy of the files from that site, and leaves the originals where they are. It goes by the names of the files; for IMDb, whose files have no fixed name, it reads the first line of new CSV files to see whether they are IMDb's. At any other time it does not look in that folder.

Otium also reads which games Steam and Epic Games have installed or listed on this PC, so they can appear in your library. When Spotify is on this PC, Otium sees the public name of the profile that is signed in there, so that you need not type it; it is only used once you press **Connect**.

## What leaves your PC

Otium talks directly to the services below, over the internet, to do what you ask of it. Like any website you open, each of them sees your internet address and what was asked for, and handles that under its own privacy policy.

- **Titles, pictures, scores and descriptions:** TMDB, TVmaze, Simkl, AniList, Kitsu, MangaDex, Steam, SteamSpy, GOG, Epic Games, the Microsoft Store, Open Library, Apple (iTunes, Books, Music), Deezer, Spotify, Wikipedia and Wikidata. They are asked for titles you search for or open, for titles in your library, and for charts and suggestions. Wikipedia and Wikidata are also told the name of the app and the address of this project, as they ask of every program; that says nothing about you.
- **Games from IGDB:** IGDB, the catalogue of games owned by Twitch, only answers to a key that must stay secret, so it cannot be put in the app. Otium therefore asks a small service of its own at `otium-library.vercel.app`, which asks IGDB. It is sent the words you type in the search, and the name, year or Steam number of a game whose page you open, and of games on your shelves that came without a cover, a year or a kind. It is not sent your name, your lists or anything that says which copy of Otium asks. The service keeps answers about games so that IGDB need not be asked twice, and keeps no record of who asked. Vercel, the company that runs it, sees your internet address as any website does, and keeps technical logs for a short time ([its privacy policy](https://vercel.com/legal/privacy-policy)). IGDB sees the question, not you. The code of the service is public, in the folder `service`.
- **Accounts you connect:** the site is asked for your lists, with the public name you typed or the permission you gave.
- **Signing in to MyAnimeList:** MyAnimeList gives an app a secret that must not be in the app either, so the same service of Otium takes part when you press **Connect**, and again when the permission has to be renewed. You sign in on MyAnimeList's own page. The service swaps MyAnimeList's answer for the permission and hands that to your PC, where it stays. It passes through the service and is not stored there. The service never sees your password or your lists; Otium asks MyAnimeList for those directly.
- **Sending changes:** only for a site where you switch it on, your ratings and list changes are sent to that site.
- **Notifications:** off until you switch them on. The services above are then asked, now and then, about titles on your list, the artists you play most, and what is given away. The comparing is done on your PC, and the messages are shown by Windows on your PC; no message goes through a server of Otium.
- **Online sync:** off until you sign in with Google under **Settings**, **Online sync**. Otium then keeps a copy of your library, ratings, notes, plans, diary, settings, your profile picture and banner, covers of your own, and the name of each PC, in a hidden folder of your own Google Drive, so your other PCs can read it. Otium asks Google for access to that one folder for your email address, which it only shows to you and keeps on your PC, and for your name and photo, which become your name and picture in Otium if you have none there yet. It cannot see any other file in your Drive. Sign-ins, keys and the names of your accounts on other sites are never put there. **Delete the online copy** in the same place empties the folder and gives the permission back. Nobody but you and Google, which stores your Drive, has this copy, and it is used for nothing else.
- **Trailers:** played by YouTube's own player, or by Steam. YouTube may set cookies in the player.
- **New versions:** the copy from the installer asks GitHub whether there is a newer version. The copy from the Microsoft Store does not; the Store updates it.

Links you open go to your browser or to the app they belong to.

## Removing everything

The Microsoft Store copy: uninstalling Otium removes its folder and everything in it. The copy from the installer: tick the box to remove your library when you uninstall, or delete the folder yourself. What you sent to another site stays there until you remove it on that site.

## Children

Otium is not directed at children under 13 and collects no information from anyone.

## Questions and changes

Ask at [github.com/SpicyFalcon619/otium/issues](https://github.com/SpicyFalcon619/otium/issues). That page is public, so leave out anything private. Changes to this policy appear on this page with a new date.
