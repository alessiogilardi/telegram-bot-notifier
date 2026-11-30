# CLAUDE.md

Library that sends Telegram messages to chats, groups and group topics. `README.md` (in
Italian) is the user reference; the design is in
`docs/superpowers/specs/2026-11-30-telegram-bot-notifier-design.md`.

## Commands

```bash
uv sync && uv run prek install                    # setup, git hooks included
uv run pytest                                     # all tests
uv run pytest tests/test_notifier.py -k <name>    # single test
uv run ruff check && uv run ruff format --check && uv run pyright
uv run prek run --all-files --stage pre-push      # every local hook
```

## Architecture

Under `src/telegram_bot_notifier/`; the public API is what `__init__.py` exports.

- `config`: `BotConfig` (token, default destinations, retry), `Destination` (chat and optional
  topic; the only place that parses ids and `chat:topic` strings) and `RetryConfig`.
- `base_config`: settings precedence, env / `.env` > `*.local.yaml` > committed YAML. Its YAML
  loader drops base-60 integers so that `-333:42` stays a chat and topic.
- `sender`: `sendMessage` over `httpx`, HTML with a plain-text fallback.
- `notifier`: `TelegramNotifier`, all the delivery logic: destinations, concurrency, retry.
- `sync`: `TelegramNotifierSync`, a thin wrapper running the async class on an `asyncio.Runner`.
- `exceptions`: `NotificationError`.

## Invariants

- The token and chat ids never reach logs, errors or tracked files: httpx errors are not
  chained, destinations are named by position, validation errors hide their input, and
  `tests/test_repo_hygiene.py` rejects id-like numbers. The repository is meant to be public.
- No logging setup in the library, and no dependency on pywire (a development dependency,
  used only to test the wiring documented in the README).
- A message never disappears silently: no destination is an error.

## Conventions

- Python 3.15, line length 100, pyright strict on `src`.
- Code, docstrings and logs in English; README in Italian.
- Commits carry no `Co-authored-by` trailer (the `commit-msg` hook rejects it).

## Releases

A push to `main` is the release. `.github/workflows/release.yml` runs CI, then Python Semantic
Release picks the version from the commits since the last tag, commits `🔧 Release vX.Y.Z`, tags it,
publishes the GitHub Release and attaches the wheel. Nothing goes to PyPI.

So pushing or merging to `main` publishes: do it only when the user asks for it, after telling them
which version will come out.

### Steps

1. Commit with the `commit-moji` skill. The emoji that starts each subject decides the version.
2. Run the checks `.github/workflows/ci.yml` runs, all passing.
3. Confirm `git ls-remote --tags origin v0.0.0` prints the baseline tag. If it prints nothing, stop:
   without it the first run releases `v0.0.0`. The one-time setup is in `README.md`, "Release".
4. Preview the version on an up-to-date local `main` that holds the commits to release:
   `semantic-release version --print`. On other branches it releases nothing. The current version
   as output means no release.
5. With the user's go-ahead, push `main`.
6. Done when the `Release` workflow is green and, if a version was due, the GitHub Release `vX.Y.Z`
   has its `.whl`. Then `git pull --rebase --tags`.

### Choosing the emoji

- ✨ minor; 🐛 🚑️ 🩹 ⚡️ 🔒️ 📦 🔥 ⏪️ patch; every other `commit-moji` emoji releases nothing.
- A breaking change takes 💥 as its only, leading emoji, also where 🔥, 🚚 or 🏷️ would fit. Below
  1.0.0 it bumps the minor.
- 📦 releases a patch even for a development dependency.
- A squash merge keeps only the PR title as subject: start it with the emoji.

### Owned by the release

The release writes `project.version`, `CHANGELOG.md`, the `v*` tags and the project version in
`uv.lock`. Leave them to it. History and published tags stay as they are: a wrong release is fixed
by a new commit and a new release.

### Changing the setup

- A change to the `commit-moji` emoji needs both `[tool.semantic_release.commit_parser_options]` in
  `pyproject.toml` (every tag also in `allowed_tags`, with and without U+FE0F) and
  `templates/.sections.md.j2`.
- Try release changes in a throwaway clone: `--no-push` still creates a local commit and tag.

Manual release, forcing a level and recovery from failures: `README.md`, "Release".
