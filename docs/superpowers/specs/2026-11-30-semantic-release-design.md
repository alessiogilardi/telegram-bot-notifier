# Release automatiche: design

Data: 2026-11-30. Stato: approvato.

Le voci marcate **(proposta)** sono scelte di chi ha scritto il documento, non richieste esplicite.

## Intento

Release automatiche da `main` con Python Semantic Release (PSR) 10.7.0, guidate dai gitmoji della
skill `commit-moji`, senza script custom. Il repo oggi contiene solo `.gitignore`: si crea prima uno
scheletro minimo (opzione A, scelta), la libreria arriva dopo.

## Obiettivi e non obiettivi

- Obiettivi: versione in `project.version`, tag `vX.Y.Z`, `CHANGELOG.md`, GitHub Release, CI che
  blocca la release, README.
- Non obiettivi: la libreria, PyPI, template o workflow per altri repo.
- Vincolo: nessun commit, tag, push o release reale senza autorizzazione.

## Approcci

### CI prima della release

| Approccio | Pro e contro | Esito |
|---|---|---|
| `release.yml` richiama `ci.yml` (`workflow_call` locale) e il job di release ha `needs: ci` | controlli scritti una volta, dipendenza esplicita, stesso commit | **proposto** |
| `workflow_run` dopo la CI | gira sul contesto del branch di default, va verificato a mano commit ed esito | scartato |
| Un solo workflow | semplice, ma mescola CI delle PR e permessi di release | scartato |

### Categorie del changelog

| Approccio | Pro e contro | Esito |
|---|---|---|
| Template Jinja in `templates/` (funzione nativa di PSR) | categorie leggibili e sezione breaking; due o tre file da mantenere | **proposto** |
| Template predefinito | nessun file, ma i titoli sono le sole emoji e 💥 senza corpo non finisce in "Breaking Changes" | scartato |
| Parser Python custom | duplica la logica della skill | scartato |

## Scheletro **(proposta)**

- `pyproject.toml`: backend `uv_build`, `requires-python = ">=3.15"`, `version = "0.0.0"`, nessuna
  dipendenza runtime, autore senza email; dev: ruff, pyright, pytest.
- `.python-version`, `uv.lock`, `src/telegram_bot_notifier/{__init__.py,py.typed}`, un test di
  importazione, `README.md` in italiano.
- ruff e pyright configurati come nel design della libreria. prek e xdist restano a quel lavoro.

## Configurazione PSR

- `version_toml = ["pyproject.toml:project.version"]`, `tag_format = "v{version}"`.
- Solo il branch `main` rilascia.
- `allow_zero_version = true`, `major_on_zero = false`: sotto 1.0, 💥 incrementa la minor.
- `commit_message = "🔧 Release v{version}"` più il corpo automatico.
- `commit_parser = "emoji"`, con le emoji Unicode e, dove esiste U+FE0F, entrambe le varianti.

| Livello | Emoji |
|---|---|
| major | 💥 |
| minor | ✨ |
| patch | 🐛 🚑️ 🩹 ⚡️ 🔒️ 📦 🔥 ⏪️ |
| nessuna release | ♻️ 🚚 🏗️ 🏷️ 📝 ✅ 🔧 💄 💡 🌱 🎉 |

- `build_command`: installa uv se manca (l'immagine dell'action non lo include), esegue
  `uv lock --upgrade-package "$PACKAGE_NAME"` e `git add uv.lock`. Senza, dopo la prima release
  `uv sync --locked` fallirebbe. La CI controlla già la build del pacchetto.

- Tag iniziale `v0.0.0` sul commit `Initial commit`, creato a mano una volta sola prima del primo
  push dei workflow (aggiunta emersa in verifica): senza alcun tag, PSR pubblica `v0.0.0` anche se
  nessun commit richiede una release.

## Changelog

- `CHANGELOG.md` rigenerato per intero a ogni release (`mode = "init"`) **(proposta)**: template più
  semplice e coerente; le modifiche a mano si perdono.
- Sezioni: Breaking Changes (💥), Features (✨), Bug Fixes (🐛 🚑️ 🩹), Security (🔒️),
  Performance (⚡️), Dependencies (📦), Removals (🔥), Reverts (⏪️). Titoli in inglese, come i commit.
- Ogni voce ha il link al commit. Esclusi i commit senza release e quelli senza emoji.
- Le note della GitHub Release usano le stesse sezioni.

## Workflow

- `ci.yml`: su pull request, push su branch diversi da `main` e `workflow_call`. Passi:
  `uv sync --locked`, ruff check, ruff format check, pyright, pytest, `uv build`.
- `release.yml`: su push a `main`. Job `ci`, poi `release` su Ubuntu con il solo `contents: write`,
  concurrency senza cancellazione, checkout del branch riportato a `github.sha`,
  `python-semantic-release/python-semantic-release@v10.7.0` con `GITHUB_TOKEN`.
- Il wheel (`uv build --wheel --clear` nel `build_command`) viene allegato alla GitHub Release con
  `python-semantic-release/publish-action@v10.7.0`, solo se c'è stata una release (richiesta
  aggiunta dopo l'approvazione). PyPI resta escluso.
- Commit e tag fatti con `GITHUB_TOKEN` non avviano altri workflow, quindi non ci sono loop.
- Se `main` avanza durante una release, il push non forzato deve fallire; rilascia il run successivo.

## Limiti noti

- Il parser legge l'emoji solo a inizio messaggio.
- 🔥, 🚚 e 🏷️ non cambiano livello in base al contenuto: per una rottura si usa 💥.
- ⏪️ è sempre patch.
- 📦 genera una patch anche per dipendenze solo di sviluppo.
- La prima release è `v0.1.0` se tra i commit c'è almeno un ✨ o 💥; con sole patch è `v0.0.1`.
- Uno squash merge con titolo senza emoji può non generare la release attesa.
- Una protezione di `main` che impone le PR bloccherebbe il push della release.

## Rapporto con il design della libreria

Questo documento sostituisce la sezione "Rilasci" di `2026-11-30-telegram-bot-notifier-design.md`
(niente copia di `scripts/release.py`); la sezione viene aggiornata di conseguenza **(proposta)**.

## Verifica

TOML valido; parser provato su tutte le emoji e sul commit reale; versione, changelog e
`version --no-push` provati su una copia temporanea; ruff, pyright, pytest e build; YAML dei workflow.
L'esecuzione su GitHub si potrà verificare solo dopo il primo push.

## Lasciato a chi implementa

Struttura dei template, versioni delle altre action (verificate prima dell'uso), testo del README.
