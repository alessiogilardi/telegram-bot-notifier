# telegram-bot-notifier

Libreria minimale per inviare messaggi Telegram. In costruzione: per ora il repo contiene lo
scheletro del progetto e la pipeline di release.

## Sviluppo

```bash
uv sync
uv run ruff check
uv run ruff format --check
uv run pyright
uv run pytest
uv build
```

## Release

Le release sono automatiche: [Python Semantic Release](https://python-semantic-release.readthedocs.io/)
(PSR) legge i commit di `main` dall'ultimo tag e decide la versione. La configurazione è in
`pyproject.toml`, sotto `[tool.semantic_release]`. Ogni GitHub Release ha il wheel allegato. Non si pubblica su PyPI.

### Prima di tutto: il tag iniziale

Una volta sola, **prima del primo push che porta i workflow su `main`**:

```bash
git tag -a v0.0.0 3b8f9a5 -m "v0.0.0"
git push origin v0.0.0
```

Senza alcun tag, PSR pubblicherebbe `v0.0.0` anche senza commit che richiedano una release.

### Messaggi di commit

La convenzione è quella della skill `commit-moji`: `<emoji> <descrizione imperativa>`, massimo 72
caratteri, una sola emoji, all'inizio, senza scope. La skill è la fonte di verità: se cambia, vanno
aggiornati `commit_parser_options` e `templates/.sections.md.j2`.

| Emoji | Significato | Versione | Sezione del changelog |
|---|---|---|---|
| 💥 | modifica incompatibile | major (minor sotto 1.0.0) | Breaking Changes |
| ✨ | nuova funzionalità | minor | Features |
| 🐛 | correzione | patch | Bug Fixes |
| 🚑️ | hotfix critico | patch | Bug Fixes |
| 🩹 | correzione semplice | patch | Bug Fixes |
| 🔒️ | sicurezza | patch | Security |
| ⚡️ | prestazioni | patch | Performance |
| 📦 | dipendenze | patch | Dependencies |
| 🔥 | rimozione di codice o file | patch | Removals |
| ⏪️ | annullamento di modifiche | patch | Reverts |
| ♻️ | ristrutturazione | nessuna | - |
| 🚚 | spostamento o rinomina | nessuna | - |
| 🏗️ | cambiamento architetturale | nessuna | - |
| 🏷️ | tipi e interfacce | nessuna | - |
| 📝 | documentazione | nessuna | - |
| ✅ | test | nessuna | - |
| 🔧 | configurazione e tooling | nessuna | - |
| 💄 | formattazione e nomi | nessuna | - |
| 💡 | commenti | nessuna | - |
| 🌱 | dati iniziali | nessuna | - |
| 🎉 | commit iniziale | nessuna | - |

Regole da ricordare:

- Vince il livello più alto tra i commit dall'ultimo tag.
- Un commit senza una di queste emoji all'inizio, anche con la forma `:sparkles:`, non genera
  release e non compare nel changelog.
- Se una modifica rompe l'API pubblica si usa **💥 come unica emoji**, anche quando la skill
  suggerirebbe 🔥, 🚚 o 🏷️ con livello più alto. `✨ 💥 …` vale solo minor. Un footer
  `BREAKING CHANGE:` viene ignorato.
- ⏪️ è sempre patch, qualunque sia il commit annullato. 🏷️ non genera release anche se cambia una
  firma pubblica.
- 📦 genera una patch anche per dipendenze di solo sviluppo.
- Con lo squash merge, il titolo della PR deve iniziare con l'emoji.
- Per passare a 1.0.0 serve una scelta esplicita (vedi "Release manuale").

### Cosa succede a ogni push su `main`

1. `.github/workflows/release.yml` richiama `ci.yml` (lock, ruff, pyright, pytest, build).
2. Solo se la CI passa, il job `release` esegue l'action ufficiale PSR sul commit testato.
3. Se almeno un commit richiede un bump, PSR aggiorna `project.version`, `uv.lock` e
   `CHANGELOG.md`, costruisce il wheel, crea il commit `🔧 Release vX.Y.Z` e il tag `vX.Y.Z`, li carica, pubblica la
   GitHub Release e le allega il wheel. Altrimenti non cambia nulla.

Il commit di release è fatto con `GITHUB_TOKEN`, quindi non avvia altri workflow. Le release sono
serializzate (`concurrency`). `ci.yml` gira anche sulle pull request e sugli altri branch.

`CHANGELOG.md` viene rigenerato per intero: non modificarlo a mano. Dopo una release, aggiorna il
tuo clone con `git pull --rebase`.

### Impostazioni GitHub

- Settings → Actions → General → *Actions permissions*: consentire `actions/checkout`,
  `astral-sh/setup-uv`, `python-semantic-release/python-semantic-release` e
  `python-semantic-release/publish-action`.
- *Workflow permissions* può restare in sola lettura: il job di release chiede `contents: write`.
- Nessun ruleset o branch protection che impedisca a `github-actions[bot]` di fare push su `main`
  o di creare tag `v*`.
- Nessun secret da configurare.

### Verificare la prossima versione

```bash
uv tool install python-semantic-release==10.7.0
semantic-release --version
semantic-release version --print              # prossima versione
semantic-release version --print-tag          # prossimo tag
semantic-release version --print-last-released-tag
```

Eseguili su `main` aggiornato, tag compresi (`git pull --tags`). Se stampa la versione attuale, non
c'è nulla da rilasciare. L'avviso `Token value is missing!` è normale in locale.

### Release manuale

Prova in locale, in una copia usa e getta (`--no-push` **crea comunque commit e tag locali**):

```bash
git clone . /tmp/release-trial && cd /tmp/release-trial
git remote set-url origin https://github.com/alessiogilardi/telegram-bot-notifier.git
git remote set-url --push origin disabled
semantic-release version --no-push --no-vcs-release
git show --stat HEAD && cat CHANGELOG.md
```

Il primo `set-url` serve ai link del changelog; il secondo impedisce ogni push.

`semantic-release --noop version` mostra le operazioni senza eseguirle.

Il wheel della prova è in `dist/`.

Release vera dal proprio computer, solo se Actions non è utilizzabile. Salta la CI: eseguire prima
i comandi di "Sviluppo". Serve un token con permesso *Contents: write* sul repo, passato solo
tramite ambiente.

```bash
git switch main && git pull --tags
GH_TOKEN=... semantic-release version
GH_TOKEN=... semantic-release publish --tag vX.Y.Z   # allega il wheel
```

`--patch`, `--minor` e `--major` forzano il livello; `semantic-release version --major` è il modo
per uscire dalla serie 0.x.

### In caso di errore

| Sintomo | Intervento |
|---|---|
| CI fallita | Correggere e fare un nuovo push: il run successivo rilascia anche i commit rimasti. |
| `main` avanzato durante la release | Nessun intervento: rilascia il run del push più recente. |
| Push rifiutato (403 o branch protetto) | Controllare le impostazioni GitHub, poi *Re-run failed jobs* (se `main` non è avanzato). |
| Commit e tag presenti, GitHub Release mancante | `GH_TOKEN=... semantic-release changelog --post-to-release-tag vX.Y.Z` |
| `... has already been released!` con commit da rilasciare | Esiste un tag con quella versione fuori da `main`. Non sovrascriverlo: capire da dove viene; per saltare quel numero, forzare il livello successivo. |
| GitHub Release senza wheel | Dal tag: `git switch --detach vX.Y.Z && uv build --wheel --clear && GH_TOKEN=... semantic-release publish --tag vX.Y.Z`, poi `git switch main`. |
| Versione sbagliata già pubblicata | Non riscrivere la storia né spostare tag: correggere con un nuovo commit e una nuova release. |

Mai `git push --force`.
