# CHANGELOG

## v0.1.0 (2026-11-30)

### Features

- ✨ Export the public API and test the pywire wiring ([`37f914e`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/37f914ea668a7d5276ed26bbb9136f40a3c01712))
- ✨ Add the synchronous notifier ([`99c2672`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/99c26721c429a4806e7e5456c00d750439fd3072))
- ✨ Add the async notifier with per-send destinations ([`dd35ef3`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/dd35ef3fecdff2c656b694d116c5672552cc75b5))
- ✨ Add the Telegram sender with topic support ([`d23ba04`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/d23ba04b0c05c46fc8f233f5759ffa98c642cde9))
- ✨ Add the bot config with chat and topic destinations ([`d96cdb3`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/d96cdb326c4105a946c619b8f624a54f435b4853))

### Bug Fixes

- 🐛 Explain refusals, reject odd destinations and closed sends ([`1d021aa`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/1d021aadc04e3a906cf9905356e71e71c1e5abba))
- 🐛 Reject bad tokens and booleans, read YAML chat:topic correctly ([`acd588d`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/acd588d4d904c2096427b6d0e6bd327187826280))
- 🐛 Let threads share the synchronous notifier ([`ad6b670`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/ad6b67002460851d78e60f4471e52aa964452d10))

### Security

- 🔒️ Drop the httpx error from sender failures ([`d6f68ed`](https://github.com/alessiogilardi/telegram-bot-notifier/commit/d6f68edf81a1fab9f00e39fbd974505695932b74))
