# Semantic Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Release automatiche da `main` con Python Semantic Release (PSR) su uno scheletro minimo.

**Architecture:** configurazione tutta in `pyproject.toml`; tre template Jinja per le categorie;
`release.yml` richiama `ci.yml` e rilascia solo se passa.

**Tech Stack:** uv 0.13.9, Python 3.15, ruff, pyright, pytest, PSR 10.7.0, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-30-semantic-release-design.md`

## Global Constraints

- Nessun commit, tag, push o release nel repo reale; le prove di release si fanno in una copia temporanea.
- Nessuno script custom, nessuna dipendenza runtime, nessuna pubblicazione PyPI.
- `requires-python = ">=3.15"`, `version = "0.0.0"`, tag `v{version}`, autore senza email.
- Emoji e livelli esattamente come nella tabella della spec.

## Review Focus

- Emoji senza U+FE0F: stesso livello e stessa sezione di quella completa.
- Release con soli commit senza bump: nessuna versione, nessun file modificato.
- 💥 senza corpo: compare in "Breaking Changes", nel changelog e nelle note.
- `uv sync --locked` dopo il commit di release: passa.
- Action eseguita in un container senza uv: `build_command` funziona.

---

### Task 1: Scheletro e CI

**Files:** Create `pyproject.toml`, `.python-version`, `src/telegram_bot_notifier/{__init__.py,py.typed}`,
`tests/test_package.py`, `uv.lock`, `.github/workflows/ci.yml`

**Interfaces:** Produces: job di CI richiamabile con `uses: ./.github/workflows/ci.yml`.

- [ ] Scrivere `tests/test_package.py::test_package_imports` (`importlib.import_module("telegram_bot_notifier").__all__ == []`) e `pyproject.toml`; `uv run pytest` deve fallire.
- [ ] Creare il package con `__all__: list[str] = []`; `uv run pytest` passa.
- [ ] `ci.yml`: trigger `pull_request`, `push.branches-ignore: [main]`, `workflow_call`; `permissions: contents: read`; `actions/checkout@v7.0.1`, `astral-sh/setup-uv@v10.4.0`.
- [ ] Verifica: `uv sync --locked`, `ruff check`, `ruff format --check`, `pyright`, `pytest`, `uv build`: tutti con exit 0.

### Task 2: PSR, template e workflow di release

**Files:** Modify `pyproject.toml`; Create `templates/{CHANGELOG.md.j2,.release_notes.md.j2,.sections.md.j2}`,
`.github/workflows/release.yml`

**Interfaces:** Consumes: `ci.yml`. Produces: macro `sections(release)` in `.sections.md.j2`, usata dagli altri due.

- [ ] `[tool.semantic_release]` come da spec; `allowed_tags` va scritto per intero (il default non segue le altre liste).
- [ ] Il filtro dei commit sta nel template (solo i tipi con una sezione), senza `exclude_commit_patterns`.
- [ ] `release.yml`: `push` su `main`; job `ci`; job `release` con `needs: ci`, `contents: write`, concurrency `cancel-in-progress: false`, `git reset --hard ${{ github.sha }}`, action `@v10.7.0`.
- [ ] Verifica in copia temporanea: livello per ogni emoji (con e senza U+FE0F); commit reale → nessuna release; ✨ → `0.1.0`; 🐛 → patch; 💥 sotto 1.0 → minor; `version --no-push --no-vcs-release` crea commit `🔧 Release vX.Y.Z` e tag; changelog e note con le sezioni; `uv sync --locked` passa; seconda esecuzione → nessuna release; tag esistente non sovrascritto.
- [ ] Verifica dell'action in Docker (se disponibile) su copia temporanea, senza push.
- [ ] YAML validato con `actionlint`.

### Task 3: Documentazione

**Files:** Create `README.md`; Modify la sezione "Rilasci" di `docs/superpowers/specs/2026-11-30-telegram-bot-notifier-design.md`

- [ ] README: gitmoji e livelli, processo, workflow, impostazioni GitHub, release manuale, prossima versione, errori.
- [ ] Ogni comando documentato viene eseguito nella copia temporanea o confrontato con `--help`.
- [ ] `git status` finale: nessun commit, tag o file estraneo.
