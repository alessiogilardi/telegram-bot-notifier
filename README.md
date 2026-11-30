# telegram-bot-notifier

Libreria minimale per inviare messaggi Telegram a chat private, gruppi e topic dei gruppi, con
interfaccia sincrona e asincrona. Richiede Python 3.15. Solo invio: non riceve messaggi.

## Installazione

Nel `pyproject.toml` del progetto che la usa:

```toml
[project]
dependencies = ["telegram-bot-notifier"]

[tool.uv.sources]
telegram-bot-notifier = { git = "https://github.com/alessiogilardi/telegram-bot-notifier.git", tag = "v0.1.0" }
```

Serve un tag di release esistente e un repository leggibile da chi installa (pubblico, oppure
con credenziali git).

## Uso

Sincrono, per script e codice senza asyncio:

```python
from telegram_bot_notifier import TelegramNotifierSync

with TelegramNotifierSync() as tn:
    tn.send("<b>Backup</b> finito")
```

Asincrono:

```python
import asyncio

from telegram_bot_notifier import TelegramNotifier


async def main() -> None:
    async with TelegramNotifier() as tn:
        await tn.send("<b>Backup</b> finito")


asyncio.run(main())
```

- Senza argomenti il notifier carica `BotConfig()`; si può anche passargli una config (vedi
  "Config dal codice").
- Il testo è in HTML di Telegram (`<b>`, `<i>`, `<code>`...). Se Telegram rifiuta il markup, il
  messaggio viene reinviato come testo semplice.
- Senza `with`, chiudere con `await tn.aclose()` (asincrono) o `tn.close()` (sincrono).
- `TelegramNotifierSync` non funziona dentro un event loop attivo (per esempio in una route
  `async`): lì si usa `TelegramNotifier`.
- Un `TelegramNotifierSync` si può condividere tra thread: gli invii avvengono uno alla volta,
  quindi un invio in attesa di un retry fa aspettare anche gli altri.

## Cosa e dove

Chi usa la libreria sceglie il testo e, se vuole, la destinazione di ogni invio:

```python
from telegram_bot_notifier import Destination, TelegramNotifierSync

topic = Destination(chat_id=-333, topic_id=42)

with TelegramNotifierSync() as tn:
    tn.send("alle chat configurate")
    tn.send("a una chat o a un gruppo", to=-222)
    tn.send("a un topic", to=topic)
    tn.send("a più destinazioni", to=[111, topic])
```

`to` sostituisce, per quell'invio, le destinazioni della config.

## Configurazione

Precedenza: variabili d'ambiente `TELEGRAM_*` (o `.env`) >
`configs/bot_config.local.yaml` > `configs/bot_config.yaml`. I percorsi sono relativi alla
directory di lavoro, e i file sono quelli del progetto che usa la libreria. `example.env` e
`configs/bot_config.yaml` di questo repo sono esempi da copiare.

| Impostazione | Env | Default |
|---|---|---|
| `bot_token` (obbligatorio, solo in env o `.env`) | `TELEGRAM_BOT_TOKEN` | - |
| `chat_ids` (facoltativo) | `TELEGRAM_CHAT_IDS` | nessuna destinazione |
| `retry.max_attempts` | `TELEGRAM_RETRY__MAX_ATTEMPTS` | 5 |
| `retry.base_delay_seconds` | `TELEGRAM_RETRY__BASE_DELAY_SECONDS` | 2.0 |
| `retry.max_delay_seconds` | `TELEGRAM_RETRY__MAX_DELAY_SECONDS` | 60.0 |

`chat_ids` è facoltativo: un'applicazione che scrive sempre alle chat configurate deve
controllare all'avvio che non sia vuoto, altrimenti l'errore arriva al primo invio.

### Chat, gruppi e topic

```yaml
chat_ids:
  - 111                     # chat privata
  - -222                    # gruppo, o la sezione "General" di un gruppo con topic
  - chat_id: -333           # un topic di un gruppo
    topic_id: 42
```

In env: `TELEGRAM_CHAT_IDS=111,-222,-333:42`.

In YAML vale anche la forma breve `- -333:42`: questa libreria non applica la lettura in base 60
di YAML 1.1, che ne farebbe il numero di un'altra chat. Altri strumenti che leggono lo stesso
file potrebbero applicarla.

- La sezione "General" si indica senza `topic_id`.
- In una chat privata bisogna prima premere "Start" sul bot; in un gruppo il bot va aggiunto.
- L'id di un topic è il numero centrale nel link a un suo messaggio
  (`https://t.me/c/<gruppo>/<topic>/<messaggio>`).

### Config dal codice

```python
from telegram_bot_notifier import BotConfig, Destination, TelegramNotifier

# Il token arriva dall'ambiente, che pyright non vede: da qui il commento.
config = BotConfig(chat_ids=[Destination(chat_id=-222)])  # pyright: ignore[reportCallIssue]
notifier = TelegramNotifier(config)
```

## Errori

| Eccezione | Quando |
|---|---|
| `ValidationError` (pydantic) | config non valida, o una voce di `to` non valida (non parte nulla) |
| `ValueError` | nessuna destinazione |
| `TypeError` | `to` ha un tipo non previsto, per esempio una stringa |
| `NotificationError` | l'invio è fallito per almeno una destinazione |
| `RuntimeError` | notifier già chiuso, o classe sincrona usata dentro un event loop |

Gli errori transitori (rete, flood control, errori di Telegram) vengono ritentati per ogni
destinazione, con backoff esponenziale; quelli permanenti (bot bloccato, chat inesistente) no.

Log ed errori indicano una destinazione per posizione (`2/3`), mai per id. I log riportano anche
il motivo dato da Telegram, con eventuali id mascherati.

> **Token nei log:** a livello `INFO` o `DEBUG` le librerie `httpx` e `httpcore` scrivono l'URL
> delle richieste, che contiene il token. La libreria non configura i logger: l'applicazione
> deve tenerli almeno a `WARNING`.
>
> ```python
> import logging
>
> for name in ("httpx", "httpcore"):
>     logging.getLogger(name).setLevel(logging.WARNING)
> ```

## Con pywire

La libreria non dipende da [pywire](https://github.com/alessiogilardi/pywire); il cablaggio sta
nell'applicazione:

```python
import asyncio

from pywire import Container
from telegram_bot_notifier import BotConfig, TelegramNotifier

container = Container()
container.register(BotConfig)
container.register_async_resource(
    TelegramNotifier, lambda: TelegramNotifier(container.resolve(BotConfig))
)


async def main() -> None:
    async with container.lifespan():  # con FastAPI: pywire_lifespan
        await container.resolve(TelegramNotifier).send("ciao")


asyncio.run(main())
```

- Si può usare come chiave un `Protocol` dell'applicazione al posto di `TelegramNotifier`.
- Il notifier, e ciò che dipende da lui, si risolve solo dopo l'avvio del container.
- `register(TelegramNotifier)` e `@async_component` non sono utilizzabili: il costruttore non
  usa `Autowired`.

## Sviluppo

```bash
uv sync
uv run prek install   # hook git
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
