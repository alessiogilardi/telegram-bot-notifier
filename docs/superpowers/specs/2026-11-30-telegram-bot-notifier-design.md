# telegram-bot-notifier: design

Data: 2026-11-30. Stato: approvato.

Le voci marcate **(proposta)** sono scelte di chi ha scritto il documento, non richieste esplicite.

## Intento

Una libreria minimale che invia messaggi Telegram, come codice comune per `shelly-telegram-bot`
e `waste-calendar-bot`, con la possibilità di scrivere in chat private, gruppi e topic dei gruppi.

## Obiettivi

- Una sola implementazione dell'invio, ripresa dai due bot.
- Supporto ai topic (`message_thread_id`), che oggi nessuno dei due ha.
- Chi usa la libreria decide cosa scrivere e dove, a ogni invio.
- Ambiente Python 3.15 curato: uv, ruff, pyright.
- Nessun `from_config`: il notifier si costruisce direttamente dalla config.

## Non obiettivi

- Ricevere messaggi, comandi, webhook, long polling.
- Media, tastiere, modifica o cancellazione dei messaggi.
- CLI, server, setup del logging.
- Migrare i due bot: è un lavoro successivo, nei loro repo **(proposta)**.
- Pubblicazione su PyPI.

## Anti-obiettivi

La libreria ha fallito se un token o un chat id finisce in log, errori o file versionati, oppure
se per adottarla i bot devono riscrivere la configurazione esistente.

## Vincoli

- Il repo diventa pubblico (lo cambia il proprietario).
- Python `>=3.15`, dipendenze runtime solo `httpx` e `pydantic-settings[yaml]`.

## Approcci

| Approccio | Pro | Contro | Esito |
|---|---|---|---|
| A. Libreria installata da git per tag | una implementazione, nessun processo in più | il repo deve essere leggibile da chi deploya | **scelto**, con repo pubblico |
| B. Servizio HTTP di notifica | token in un solo posto | un processo da deployare e proteggere, punto singolo di guasto | scartato |
| C. Git submodule | nessun accesso a pacchetti | aggiornamenti, import e deploy per tag scomodi | scartato |

## Struttura

```
src/telegram_bot_notifier/
  __init__.py      API pubblica
  py.typed
  base_config.py   BaseConfig (versione di waste-calendar-bot)
  config.py        BotConfig, Destination, RetryConfig
  sender.py        TelegramHttpxSender, TelegramSendError
  notifier.py      TelegramNotifier, MessageSender
  sync.py          TelegramNotifierSync
  exceptions.py    NotificationError
```

API pubblica: `BotConfig`, `Destination`, `RetryConfig`, `TelegramNotifierSync`, `TelegramNotifier`, `MessageSender`,
`TelegramHttpxSender`, `TelegramSendError`, `NotificationError`.

## Uso

Due classi, come `Client` e `AsyncClient` di httpx:

```python
# sincrona: script e codice senza asyncio
with TelegramNotifierSync() as tn:
    tn.send("<b>Lavatrice</b> finita")

# asincrona: i due bot
async with TelegramNotifier(BotConfig()) as tn:
    await tn.send("<b>Lavatrice</b> finita")
```

- `TelegramNotifier(config=None, sender=None, sleep=asyncio.sleep)` contiene tutta la logica.
  Senza `config` carica `BotConfig()`; senza `sender` crea un `TelegramHttpxSender`. `sender` e
  `sleep` servono ai test. Ha `send`, `aclose`, `__aenter__` e `__aexit__`.
- `TelegramNotifierSync` ha gli stessi argomenti e solo `send`, `close`, `__enter__` e `__exit__`. Usa
  un `TelegramNotifier` su un proprio `asyncio.Runner`, che resta lo stesso tra un invio e
  l'altro: la logica non è duplicata.
- `TelegramNotifierSync` non si può usare dentro un event loop attivo (es. in una route `async`):
  `send` solleva un errore che indica la classe asincrona.
- `send` sincrono blocca finché l'invio, retry compresi, non è finito.

`RetryPolicy` sparisce: era un doppione di `RetryConfig`, che ora calcola anche il backoff **(proposta)**.

## Cosa e dove

```python
await tn.send("backup finito")                                    # destinazioni della config
await tn.send("backup finito", to=-222)                           # una chat
await tn.send("backup finito", to=Destination(chat_id=-333, topic_id=42))   # un topic
await tn.send("backup finito", to=[111, Destination(chat_id=-333, topic_id=42)])
```

- Firma, uguale nelle due classi **(proposta)**:
  `send(text: str, to: int | Destination | Sequence[int | Destination] | None = None)`.
- `to` sostituisce le destinazioni della config per quell'invio, non si aggiunge.
- Senza `to` si usano quelle della config. Se non ce ne sono, o se `to` è una lista vuota, `send`
  solleva `ValueError`: un messaggio non sparisce mai in silenzio.
- Il testo è libero, in HTML di Telegram come oggi.
- Un `Protocol` applicativo con il solo `send(text)` resta soddisfatto.

## Compatibilità con pywire

La libreria deve poter essere usata con [pywire](https://github.com/alessiogilardi/pywire) senza
dipenderne. Il cablaggio sta nell'applicazione:

```python
container.register(BotConfig)
container.register_async_resource(
    TelegramNotifier, lambda: TelegramNotifier(container.resolve(BotConfig))
)
```

- `container.lifespan()`, o `pywire_lifespan` con FastAPI, apre il notifier e lo chiude all'uscita.
- Per dipendere da un `Protocol` dell'applicazione (es. `Notifier`) si usa quello come chiave al
  posto di `TelegramNotifier`.
- Il notifier non è risolvibile prima di `astart()`, e nemmeno i bean che dipendono da lui.
- `register(TelegramNotifier)` e `@async_component` non si applicano: il costruttore non usa
  `Autowired`.

| Alternativa | Perché no |
|---|---|
| `Autowired` dentro la libreria | pywire diventerebbe obbligatorio per tutti |
| Modulo opzionale `telegram_bot_notifier.pywire` con `register(container)` | codice e dipendenza da mantenere per risparmiare due righe |

Verificato il 2026-11-30, su una classe asincrona di questa forma, con un prototipo usa e getta (Python 3.15.2, pywire `v0.10.0`): chiave
concreta e chiave `Protocol` funzionano, il notifier viene chiuso all'uscita, pyright strict non
segnala errori.

## Configurazione

Come oggi: env `TELEGRAM_*` / `.env` > `configs/bot_config.local.yaml` > `configs/bot_config.yaml`,
percorsi relativi alla directory di lavoro. Il nome `chat_ids` resta, così le config esistenti
funzionano senza modifiche **(proposta)**. Diventa facoltativo (default: nessuna destinazione),
perché si può indicare il destinatario a ogni invio **(proposta)**. Ogni elemento è una destinazione:

```yaml
chat_ids:
  - 111                     # chat privata
  - -222                    # gruppo (o la sezione "General" di un gruppo con topic)
  - chat_id: -333           # topic di un gruppo
    topic_id: 42
```

In env: `TELEGRAM_CHAT_IDS=111,-222,-333:42`.

- Un elemento diventa `Destination(chat_id: int, topic_id: int | None = None)`, immutabile.
- `topic_id` deve essere positivo; chiavi sconosciute sono rifiutate.
- La forma `chat:topic` vale in env e in YAML. Il loader YAML della libreria non applica gli interi
  in base 60 di YAML 1.1, che farebbero di `-333:42` un'altra chat (modifica successiva alla
  revisione).
- La sezione `retry` resta invariata.

## Invio

- `sender.py` resta quello comune ai due bot (HTML con ripiego su testo semplice, errori
  transitori e `retry_after`, token mai negli errori). In più
  `send_message(chat_id, text, topic_id=None)`, che aggiunge `message_thread_id` solo se presente,
  anche nel reinvio in testo semplice.
- Il notifier asincrono si comporta come in `waste-calendar-bot`: invio concorrente, retry indipendente per
  destinazione, `NotificationError` se almeno una fallisce.
- Log ed errori indicano una destinazione per posizione (`2/3`), mai per id. Per gli errori di
  Telegram i log riportano il motivo, con le sequenze simili a id mascherate (modifica successiva
  alla revisione).
- La libreria non tocca la configurazione dei logger. `httpx` a INFO scrive l'URL, quindi il token:
  il README chiede a chi la usa di tenere `httpx` e `httpcore` a WARNING (i due bot lo fanno già).

## Ambiente

- uv con build backend `uv_build`, `.python-version` = `3.15`, `uv.lock` versionato.
- ruff: riga 100, regole `E F I UP B SIM` dei due bot più `ASYNC C4 PT PTH RUF` **(proposta)**.
- pyright: `pythonVersion = "3.15"`, strict su `src`, standard su `tests`.
- pytest e pytest-xdist; hook con prek (ruff, pyright, pytest al pre-push, blocco `Co-authored-by`).
- GitHub Actions: resta il `ci.yml` del setup delle release (lock, ruff, pyright, pytest, build).
- `README.md` in italiano, `CLAUDE.md`, codice e docstring in inglese.
- `example.env`, `configs/bot_config.yaml` con i soli default.

## Test

Si portano i test di sender, notifier, config, base config e igiene del repo, adattati alle nuove
interfacce. Si aggiungono: parsing delle destinazioni (YAML ed env, casi non validi),
`message_thread_id` presente o assente (anche nel reinvio), l'argomento `to` in tutte le sue forme, nessun id nei log, la classe sincrona (più invii, chiusura,
uso dentro un event loop), e il cablaggio con
pywire (dipendenza solo di sviluppo, fissata al tag `v0.10.0`) **(proposta)**.
Nessun test chiama Telegram.

## Rilasci

Python Semantic Release su GitHub Actions: vedi `2026-11-30-semantic-release-design.md`. Niente
`scripts/release.py`. Prima versione: `v0.1.0`. Tag e push non fanno parte dell'implementazione
senza conferma esplicita.

## Repo pubblico

- Il test di igiene blocca numeri simili a chat id reali; negli esempi solo segnaposto.
- In `pyproject.toml` l'autore compare solo per nome, senza email **(proposta)**.
- Nessun file di licenza per ora **(proposta)**.

## Migrazione dei bot (successiva)

Aggiungere la dipendenza per tag, eliminare il package `bot` locale, importare `NotificationError`
dalla libreria, sostituire `from_config(config)` con `TelegramNotifier(config)`, allargare a
`BaseSettings` il vincolo di tipo di `_load`. Shelly passerebbe da chat id nei log alle posizioni.

I due bot, che scrivono sempre alle chat configurate, devono controllare all'avvio che `chat_ids`
non sia vuoto: la libreria non lo impone più.

## Lasciato a chi implementa

Nomi interni, organizzazione dei test, testo di README e CLAUDE.md.
