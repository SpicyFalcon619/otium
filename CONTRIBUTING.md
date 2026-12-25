# Helping with Otium

Bug reports, ideas and code are all welcome. For anything larger than a small fix, open an [issue](https://github.com/otium-library/otium/issues) first, so that nobody builds something twice or in vain.

## Report a problem

Say which version you have (**Settings**, **Updates**), what you did, what you expected and what happened. `%APPDATA%\Otium\app.log` often has the reason. Issues are public: take out anything private before you paste it.

## Change the code

1. Get the tools: Windows, Python 3.10 or newer, the .NET 10 SDK and the C++ build tools of Visual Studio.
2. Make a branch from `main`, named after what it does, for example `fix-search-focus`.
3. Work on a copy of a library, never on your real one. `EH_HOME` moves the data folder, `EH_PORT` the port, and `EH_NO_AUTOSYNC=1` keeps the copy quiet.
4. Run the tests: `python -m unittest discover -s tests`. If you changed how something looks, build a debug version and run `python tests/window.py <build> <pictures>` as well, and look at the pictures in both themes.
5. Open a pull request that says what changed and why, with a picture if it can be seen. GitHub runs the same tests. It is merged when they pass and somebody else has read it.

[AI-CONTEXT.md](AI-CONTEXT.md) explains how the parts work together and the rules that are easy to miss. It is written for AI assistants, and just as useful for people.

## What must stay true

- The engine uses Python's standard library only.
- Nothing is sent to one of a person's accounts unless they switched that on, and Otium never deletes anything there.
- No passwords, cookies or session tokens of other sites or programs are read.
- No keys, sign-ins or personal lists in the repository, not even in a test.
- A fault in one title is usually a fault in hundreds: fix the cause for all of them.

By contributing you agree that your work is published under the [MIT licence](LICENSE).
