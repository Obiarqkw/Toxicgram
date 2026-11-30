# Toxicgram original iOS port — phase 1
Source base: TelegramMessenger/Telegram-iOS 12.10, pinned to 72e573e8b69f8f12736ac6086c826ab10e37d242 (Xcode 26.6).
The build checks out the original project and recursive submodules; the overlay is
public and reproducible. Original app target and native modules remain in use.
Keep the upstream license and notices when redistributing.

This is not a finished replacement of Telegram's complete interface. The temporary
Toxicgram REST screens from v0.1 are hosted by an independent delegate inside
the original build, and the original SolidRoundedButton and animated-sticker
renderer are integrated. The stock Telegram account bootstrap is not invoked.
No Telegram API credentials are used; compile-time placeholders are not valid
credentials. Stock app extensions are disabled until migrated to Toxicgram.
The user's session stays on the Toxicgram server; no database changes.

Original ChatList, ChatController, authorization flow, settings and gift sheet
need adapters to the Toxicgram REST data model/Postbox before they can be used
as complete screens. Do not present an unmodified official client as Toxicgram.
The new build is an unsigned development artifact, not installable without Apple
signing. Actual build and runtime testing are required.

Local build: fetch pinned upstream recursively; run prepare.py once against it;
run the same Make.py command as CI with Xcode 26.6. Use your Apple team for signed builds.
