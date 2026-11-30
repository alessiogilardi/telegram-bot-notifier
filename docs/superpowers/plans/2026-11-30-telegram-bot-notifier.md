# telegram-bot-notifier Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una libreria che invia messaggi Telegram a chat, gruppi e topic, con interfaccia asincrona e sincrona.

**Architecture:** Si porta il package `bot` di `waste-calendar-bot` nello scaffold esistente, aggiungendo `Destination` (chat più topic opzionale) e la scelta dei destinatari a ogni invio. La logica sta in `TelegramNotifier` (async); `TelegramNotifierSync` la esegue su un `asyncio.Runner`.

**Tech Stack:** Python 3.15, uv, httpx, pydantic-settings, ruff, pyright, pytest, prek; pywire solo nei test.

**Spec:** `docs/superpowers/specs/2026-11-30-telegram-bot-notifier-design.md` (per i rilasci: `2026-11-30-semantic-release-design.md`)

**Sorgente da portare** (indicata sotto come `$W`): `/Users/alessio.gilardi/PycharmProjects/Personal/waste-calendar-bot`. Sola lettura.

## Global Constraints

- `requires-python = ">=3.15"`; dipendenze runtime solo `httpx>=0.28.1` e `pydantic-settings[yaml]>=2.16.3`.
- ruff e pyright restano configurati come in `pyproject.toml`: riga 100, regole `E F I UP B SIM ASYNC C4 PT PTH RUF`, strict su `src`.
- Codice, docstring e log in inglese; README in italiano.
- Token e chat id mai in log, errori o file versionati. Negli esempi solo id corti (`111`, `-222`, `-333`).
- La libreria non configura i logger.
- Non toccare `project.version`, `CHANGELOG.md`, `.github/workflows/`, `templates/`, `[tool.semantic_release*]`.
- Si lavora sul branch `feat/library`. **Nessun push, merge su `main` o tag:** un push su `main` pubblica una release.
- Commit con la skill `commit-moji`, senza trailer `Co-authored-by` (l'hook lo rifiuta).
- Nessun test chiama Telegram.
- Controlli di ogni task, prima del commit: `uv run ruff check && uv run ruff format --check && uv run pyright && uv run pytest`, tutti con exit 0. Il codice copiato si adatta alle regole ruff più severe, senza `noqa` a livello di file.

## Review Focus

- `to="222"` (una stringa è una sequenza): `TypeError`, nessun invio alle chat `2`. Task 4.
- Config non valida (`TELEGRAM_CHAT_IDS=111,abc123456`): il testo dell'errore non contiene i valori. Task 2.
- `chat_ids:` in YAML con tutte le voci commentate (valore nullo): nessuna destinazione, nessun errore. Task 2.
- Una voce non valida in una lista `to`: errore prima di qualunque invio. Task 4.
- Classe sincrona chiusa due volte, o `send` dopo `close`: la prima è innocua, la seconda dà `RuntimeError` chiaro. Task 5.

---

### Task 1: Dipendenze, hook e igiene del repo

**Files:**
- Modify: `pyproject.toml` (`dependencies`, gruppo `dev`), `uv.lock`, `.gitignore`
- Create: `.pre-commit-config.yaml`, `tests/test_repo_hygiene.py`

**Interfaces:** Produces: hook `pre-commit`, `commit-msg`, `pre-push`; dipendenze installate per i task successivi.

- [ ] **Step 1:** `git switch -c feat/library`, poi committare il design aggiornato e questo piano (`📝`).
- [ ] **Step 2:** `uv add "httpx>=0.28.1" "pydantic-settings[yaml]>=2.16.3"` e `uv add --dev "prek>=0.5.11" "pytest-xdist>=3.8.0"`.
- [ ] **Step 3:** Copiare `$W/.pre-commit-config.yaml`; aggiungere in cima `exclude: ^(templates/|CHANGELOG\.md$)`, perché quei file appartengono alla release.
- [ ] **Step 4:** Aggiungere a `.gitignore`: `configs/*.local.yaml`, `.env.*`, `!example.env`.
- [ ] **Step 5:** Copiare senza modifiche di logica `$W/tests/test_repo_hygiene.py`.
- [ ] **Step 6:** `uv run prek install && uv run prek run --all-files --stage pre-push`. Atteso: tutti gli hook passano. Controllare con `git diff --stat` che nessun hook abbia riscritto file fuori da questo task.
- [ ] **Step 7:** `git check-ignore configs/bot_config.local.yaml .env` stampa entrambi i percorsi; `git check-ignore example.env` non stampa nulla.
- [ ] **Step 8:** Commit (`🔧`).

---

### Task 2: Configurazione, destinazioni ed eccezioni

**Files:**
- Create: `src/telegram_bot_notifier/{base_config,config,exceptions}.py`, `configs/bot_config.yaml`, `example.env`
- Test: `tests/conftest.py`, `tests/test_base_config.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `BaseConfig(BaseSettings)`: identica a `$W/src/waste_calendar_bot/commons/base_config.py`.
  - `NotificationError(Exception)`.
  - `Destination(BaseModel)`: `chat_id: int`, `topic_id: int | None = None` (`gt=0`); `frozen=True, extra="forbid", hide_input_in_errors=True`. `Destination.model_validate` accetta anche un `int` e una stringa `"chat"` o `"chat:topic"` (validatore `mode="before"`, unico punto di conversione).
  - `RetryConfig`: campi, default e validatore di `$W/.../bot/config.py`, più `backoff(self, failed_attempt: int) -> float` = `min(max_delay_seconds, base_delay_seconds * 2 ** (failed_attempt - 1))`.
  - `BotConfig(BaseConfig)`: `env_prefix="TELEGRAM_"`, `yaml_file=("configs/bot_config.yaml", "configs/bot_config.local.yaml")`, `hide_input_in_errors=True`; `bot_token: SecretStr`; `chat_ids: Annotated[list[Destination], NoDecode, Field(default_factory=list)]`; `retry: RetryConfig`. Un validatore `mode="before"` su `chat_ids` divide la stringa env sulle virgole (scartando i vuoti) e trasforma `None` in `[]`.

- [ ] **Step 1: Test.** `tests/conftest.py`: fixture autouse che fa `chdir(tmp_path)` e rimuove `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_IDS`. Portare `$W/tests/test_base_config.py` e `$W/tests/test_bot_config.py` (come `test_config.py`), con queste differenze:
  - gli attesi di `chat_ids` diventano liste di `Destination`;
  - spariscono i casi "nessuna chat → errore": senza chat, o con `""`, `" "`, `","`, `chat_ids == []`; il token mancante resta un errore;
  - `example.env` copiato in `.env` produce una config valida con `chat_ids == []`.

  Nuovi test:

```python
def test_yaml_accepts_plain_chats_and_topics() -> None:  # token in env
    write_yaml("chat_ids:\n  - 111\n  - -222\n  - chat_id: -333\n    topic_id: 42\n")
    assert BotConfig().chat_ids == [
        Destination(chat_id=111),
        Destination(chat_id=-222),
        Destination(chat_id=-333, topic_id=42),
    ]
```

  - `test_env_accepts_chat_colon_topic`: `"111,-222, -333:42"` → le stesse tre destinazioni.
  - `test_quoted_chat_colon_topic_in_yaml`: `- "-333:42"` → `Destination(chat_id=-333, topic_id=42)`.
  - `test_null_chat_ids_in_yaml_means_none`: `"chat_ids:\n  # - 111\n"` → `[]`.
  - `test_invalid_destinations_are_rejected`, parametrizzato su env `"abc"`, `"1,abc"`, `"-333:"`, `"-333:0"`, `"-333:-1"`, `"1:2:3"` e YAML `chat_ids: [{chat_id: 1, topic: 2}]`, `chat_ids: [{topic_id: 2}]`, `chat_ids: 111`: `ValidationError`.
  - `test_validation_errors_hide_the_values`: env `"111,abc123456"` e `Destination.model_validate("abc123456")`; `"123456" not in str(excinfo.value)`.
  - `test_backoff_doubles_and_is_capped`: `RetryConfig(max_attempts=4, base_delay_seconds=10, max_delay_seconds=15)`; `[backoff(n) for n in (1, 2, 3)] == [10, 15, 15]`; con i default `[2, 4, 8]`.
- [ ] **Step 2:** `uv run pytest tests/test_config.py tests/test_base_config.py`. Atteso: FAIL in import.
- [ ] **Step 3:** Implementare i tre moduli. `configs/bot_config.yaml`: come `$W/configs/bot_config.yaml`, con l'esempio nei commenti che mostra le tre forme di destinazione e l'avviso sulla base 60. `example.env`: solo la sezione Telegram di `$W/example.env`, con `TELEGRAM_CHAT_IDS=<id>,<id>:<topic>` commentato.
- [ ] **Step 4:** Controlli del task. Atteso: PASS.
- [ ] **Step 5:** Commit (`✨`).

---

### Task 3: Sender con topic

**Files:**
- Create: `src/telegram_bot_notifier/sender.py`
- Test: `tests/test_sender.py`

**Interfaces:**
- Produces: `TelegramSendError(message: str, *, transient: bool, retry_after: float = 0.0)`; `TelegramHttpxSender(token: str, *, base_url: str = ..., timeout: float = 10.0, transport: httpx.AsyncBaseTransport | None = None)` con `async send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None` e `async aclose(self) -> None`.

- [ ] **Step 1: Test.** Portare `$W/tests/test_telegram_httpx_sender.py`. Aggiungere:
  - `test_topic_is_sent_as_message_thread_id`: con `topic_id=42` il body è `{"chat_id": -333, "text": "hello", "parse_mode": "HTML", "message_thread_id": 42}`; senza topic la chiave non c'è (già coperto dal test portato sul body esatto).
  - `test_plain_text_resend_keeps_the_topic`: dopo un 400 `can't parse entities`, il secondo body ha `message_thread_id == 42` e non ha `parse_mode`.
- [ ] **Step 2:** `uv run pytest tests/test_sender.py`. Atteso: FAIL in import.
- [ ] **Step 3:** Copiare `$W/.../bot/sender.py` e aggiungere `topic_id`.
- [ ] **Step 4:** Controlli del task. Atteso: PASS.
- [ ] **Step 5:** Commit (`✨`).

---

### Task 4: Notifier asincrono

**Files:**
- Create: `src/telegram_bot_notifier/notifier.py`
- Test: `tests/fakes.py`, `tests/test_notifier.py`

**Interfaces:**
- Consumes: Task 2 e 3.
- Produces:

```python
class MessageSender(Protocol):
    async def send_message(self, chat_id: int, text: str, topic_id: int | None = None) -> None: ...
    async def aclose(self) -> None: ...

class TelegramNotifier:
    config: BotConfig
    def __init__(self, config: BotConfig | None = None, sender: MessageSender | None = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None: ...
    async def send(self, text: str,
                   to: int | Destination | Sequence[int | Destination] | None = None) -> None: ...
    async def aclose(self) -> None: ...
    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exc_info: object) -> None: ...
```

  `tests/fakes.py` esporta `FakeSender` e `SleepRecorder` (usati anche dal Task 5): quelli di `$W/tests/test_telegram_notifier.py`, con `delivered: list[tuple[int, str, int | None]]`. Se l'import richiede configurazione, aggiungere `pythonpath = ["tests"]` a pytest e `extraPaths = ["tests"]` a pyright.

- [ ] **Step 1: Test.** Portare `$W/tests/test_telegram_notifier.py`: `RetryPolicy` diventa `RetryConfig` dentro una `BotConfig(bot_token="123:abc", chat_ids=[...], retry=...)`; spariscono i test su `from_config`. I messaggi restano `delivery failed for chats: 1/3, 3/3` e `chat=1/2 attempt=2/3`. Il logger è `telegram_bot_notifier.notifier`. Nuovi test:
  - `test_default_destinations_come_from_the_config`: chat `111` e topic `(-333, 42)` → `delivered` contiene `(111, "hello", None)` e `(-333, "hello", 42)`.
  - `test_to_replaces_the_configured_destinations`, parametrizzato su `to=-222`, `to=Destination(chat_id=-333, topic_id=42)`, `to=[444, Destination(chat_id=-333, topic_id=42)]`, `to=(444,)`: arrivano solo quelle.
  - `test_to_works_without_configured_chats`.
  - `test_no_destination_is_an_error`: config senza chat con `to=None`, e `to=[]` con config piena: `ValueError`, `delivered == []`.
  - `test_a_string_destination_is_rejected`: `to="222"` (con `# pyright: ignore`): `TypeError`, `delivered == []`.
  - `test_an_invalid_item_stops_everything`: `to=[111, "abc"]`: `ValidationError`, `delivered == []`.
  - `test_failures_are_labelled_by_position_in_to`: seconda di due destinazioni in `to` fallisce: `chats: 2/2$`.
  - `test_chat_ids_never_reach_logs_or_errors` (portato), usato anche con `to`.
  - `test_async_with_closes_the_sender`: `sender.closed` dopo il blocco, anche se il corpo solleva.
  - `test_without_arguments_it_loads_the_config`: `TELEGRAM_BOT_TOKEN` in env → `TelegramNotifier(sender=FakeSender()).config.chat_ids == []`.
  - `test_delivers_through_the_real_sender`: fixture `fake_telegram` portata da `$W/tests/conftest.py` (solo quella e il suo handler), `TelegramHttpxSender("123:abc", base_url=fake_telegram)`, `send` senza errori.
- [ ] **Step 2:** `uv run pytest tests/test_notifier.py`. Atteso: FAIL in import.
- [ ] **Step 3:** Portare `$W/.../bot/notifier.py`. Tutte le destinazioni di `to` si validano (`Destination.model_validate`) prima del primo invio; `str` e `bytes` sollevano `TypeError`. Senza `sender` si crea `TelegramHttpxSender(config.bot_token.get_secret_value())`; `BotConfig()` richiede un `pyright: ignore[reportCallIssue]` mirato.
- [ ] **Step 4:** Controlli del task. Atteso: PASS.
- [ ] **Step 5:** Commit (`✨`).

---

### Task 5: Notifier sincrono

**Files:**
- Create: `src/telegram_bot_notifier/sync.py`
- Test: `tests/test_sync.py`

**Interfaces:**
- Consumes: `TelegramNotifier`, `FakeSender`.
- Produces: `TelegramNotifierSync` con lo stesso `__init__` e la stessa firma di `send` (non async), `close() -> None`, `__enter__() -> Self`, `__exit__(*exc_info: object) -> None`.

- [ ] **Step 1: Test.**
  - `test_with_sends_and_closes`: due `send`, uno con `to=-222`; entrambi consegnati, `sender.closed` all'uscita.
  - `test_without_arguments`: `TELEGRAM_BOT_TOKEN` in env, `TelegramNotifierSync(sender=FakeSender())` funziona con `to=111`.
  - `test_every_send_runs_on_the_same_loop`: un sender che registra `asyncio.get_running_loop()` vede lo stesso oggetto in due invii.
  - `test_errors_propagate`: sender che fallisce → `NotificationError`; il sender viene comunque chiuso.
  - `test_close_is_idempotent`: due `close()`, un solo `aclose` del sender.
  - `test_send_after_close_is_an_error`: `RuntimeError`, match `closed`.
  - `test_inside_a_running_loop_it_points_to_the_async_class`: dentro `asyncio.run`, `send` solleva `RuntimeError` con match `use TelegramNotifier` e `delivered == []`. Il test gira con `-W error::RuntimeWarning`: nessuna coroutine non attesa.
- [ ] **Step 2:** `uv run pytest tests/test_sync.py`. Atteso: FAIL in import.
- [ ] **Step 3:** Implementare con un `asyncio.Runner` per istanza. Il controllo del loop attivo precede la creazione della coroutine, in `send` e in `close`. `close` chiama `aclose` sul runner e chiude il runner in un `finally`.
- [ ] **Step 4:** Controlli del task. Atteso: PASS.
- [ ] **Step 5:** Commit (`✨`).

---

### Task 6: API pubblica, pywire e documentazione

**Files:**
- Modify: `src/telegram_bot_notifier/__init__.py`, `tests/test_package.py`, `pyproject.toml`, `uv.lock`, `README.md`, `CLAUDE.md`
- Test: `tests/test_pywire.py`

**Interfaces:** Produces: `__all__` = `BotConfig`, `Destination`, `MessageSender`, `NotificationError`, `RetryConfig`, `TelegramHttpxSender`, `TelegramNotifier`, `TelegramNotifierSync`, `TelegramSendError`.

- [ ] **Step 1: Test.** `test_package.py`: `set(__all__)` è esattamente l'insieme sopra e ogni nome è un attributo del package. `uv add --dev "pywire @ git+https://github.com/alessiogilardi/pywire.git" --tag v0.10.0`. `test_pywire.py`, con il cablaggio della spec (factory con `FakeSender`):
  - chiave `TelegramNotifier`: un `@dataclass` o classe con `notifier: Autowired[TelegramNotifier]`, registrata con `container.register` (non con il decoratore globale); dentro `container.lifespan()` invia, all'uscita `sender.closed`;
  - chiave `Protocol` con il solo `async send(self, text: str)`: stesso risultato.
- [ ] **Step 2:** `uv run pytest tests/test_package.py tests/test_pywire.py`. Atteso: FAIL (`__all__` vuoto).
- [ ] **Step 3:** Esportare i nomi. Rieseguire: PASS.
- [ ] **Step 4:** README (italiano): sostituire il paragrafo "In costruzione" con installazione per tag (`[tool.uv.sources]`, `tag = "v0.1.0"`), uso sincrono e asincrono, `to`, configurazione e precedenze, topic (forma env, mappa YAML, avviso base 60, sezione "General" senza `topic_id`), pywire, errori, avviso di tenere `httpx` e `httpcore` a WARNING. Le sezioni "Sviluppo" e "Release" restano; in "Sviluppo" aggiungere `uv run prek install`.
- [ ] **Step 5:** `CLAUDE.md`: aggiungere prima di "Releases" comandi, architettura (un paragrafo per modulo) e invarianti (niente token o chat id in output, libreria senza dipendenza da pywire e senza setup dei logger).
- [ ] **Step 6:** Verificare ogni esempio Python del README eseguendolo dallo scratchpad con un sender finto (o contro `base_url` locale), senza token reali.
- [ ] **Step 7:** `uv sync --locked && uv run prek run --all-files --stage pre-push && uv build`. Atteso: exit 0. `unzip -l dist/*.whl` mostra `py.typed` e i moduli.
- [ ] **Step 8:** Commit (`📝` per i documenti, `✨` per API e test).
