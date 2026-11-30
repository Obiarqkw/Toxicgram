# Toxicgram iOS — development 0.1.0

Native SwiftUI client for the existing Toxicgram REST API (iOS/iPadOS 17+).
This is an independent initial client, not a port of Telegram-iOS.
No Telegram API credentials or new database are needed.

Features in source: bot-issued login including +888, Keychain session storage,
personal text messages, existing groups/channels, polling, profile, Stars/Gram
balance, read-only catalog, own gift metadata and quoted NFT upgrades.
The collection currently renders metadata only. TGS rendering, gift sending,
media, calls, push notifications, and full Telegram-style interface are pending.
Live device verification is required; the code is not yet a production release.

Build on macOS: install Xcode and xcodegen, run xcodegen generate then open
Toxicgram.xcodeproj. GitHub Actions builds simulator and unsigned device IPA.
The unsigned IPA cannot be installed directly: sign with an Apple development
team and provisioning profile in Xcode, or use your own distribution signing.
