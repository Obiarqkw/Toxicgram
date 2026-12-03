# Powergram Official (unofficial Telegram client)

Separate Android build based on exteraGram 13.2.2, pinned at b4d852f48f2734a0bee1a74a0939be621612262a.
Upstream corresponding source: https://github.com/exteraSquad/exteraGram/tree/b4d852f48f2734a0bee1a74a0939be621612262a
The reproducible modifications are in official/prepare.py and the workflow. GPL-3.0-or-later with upstream additional attribution terms applies. Powergram is not endorsed by Telegram or exteraGram.

The build uses upstream MTProto and official Telegram login. It does not connect to the independent Powergram backend. It uses a separate package (com.powergram.official), the approved orange artwork, full ARM64 flavor with Python plugins. No custom API server or registration bot is involved. The upstream app updater is disabled. Attribution link remains as required by the license.

Actions secrets: TELEGRAM_API_ID, TELEGRAM_API_HASH. Optional persistent signing: POWERGRAM_OFFICIAL_KEYSTORE_BASE64, POWERGRAM_OFFICIAL_KEYSTORE_PASSWORD, keystore alias powergram. Otherwise each CI build receives a temporary signing key and cannot update a previously installed APK. Firebase/maps credentials are not configured. APKs necessarily embed Telegram app API credentials; do not distribute the test artifact publicly without understanding this. Source code does not contain these credentials.
