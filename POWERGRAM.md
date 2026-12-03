# Powergram Android development

Independent client based on the full Toxicgram Android branch. Existing REST server, account database, gift ownership, and plugin engine remain unchanged. Internal class names and API URLs deliberately remain unchanged for compatibility. New Android ID: com.powergram.original.web.

## Flashgram reference
[Flashgram source](https://github.com/linaspise/Flashgram/tree/3de37c8cfb039452be7398909461da6288babf15), GPL-2.0. Inspection confirmed that the current base already includes its gift reordering fix (68c6775a), protected rich photos (9dd68bc5), external sharing as files (8de8133d), and persistent bot keyboard back handling (977c1d01). No claim of importing new features from these already-present changes. Retain all upstream copyright and license notices.

## Signing
Development APKs use a fresh key unless the repository owner configures a private POWERGRAM_KEYSTORE_BASE64 secret containing a dedicated keystore compatible with the development Gradle signing config. Do not publish private signing keys. APK identity is checked before upload. Device installation and runtime behavior require verification.
