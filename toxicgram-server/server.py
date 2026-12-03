import hashlib, hmac, json, os, re, secrets, sqlite3, threading, time, urllib.request
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.concurrency import run_in_threadpool
import base64, binascii, gzip, io
from datetime import datetime, timezone
import calendar
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB = os.getenv("TOXICGRAM_DB", "data/toxicgram.sqlite3")
TOKEN = os.getenv("BOT_TOKEN", "")
PEPPER = os.getenv("AUTH_SECRET", "")
TTL = 30*86400

@contextmanager
def db():
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        yield c
    finally:
        c.close()

def init():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS bot_markup (message_id INTEGER PRIMARY KEY, markup TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bot_events (id INTEGER PRIMARY KEY, bot TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bot_invoices (message_id INTEGER PRIMARY KEY, bot TEXT NOT NULL, payer TEXT NOT NULL, owner TEXT NOT NULL, amount INTEGER NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL, paid INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS bot_menu (number TEXT PRIMARY KEY, menu TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bot_commands (number TEXT PRIMARY KEY, commands TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bot_manager (id INTEGER PRIMARY KEY CHECK(id=1), number TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS bot_manager_state (owner TEXT PRIMARY KEY, stage TEXT NOT NULL, name TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS bots (number TEXT PRIMARY KEY, owner TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS registration_bot_payments (id TEXT PRIMARY KEY, telegram_id INTEGER NOT NULL, number TEXT NOT NULL, currency_kind TEXT NOT NULL, xtr INTEGER NOT NULL CHECK(xtr>0), toxic_stars INTEGER NOT NULL, gram_milli INTEGER NOT NULL, created INTEGER NOT NULL, checkout_at INTEGER NOT NULL DEFAULT 0, charge_id TEXT UNIQUE, paid_at INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS registration_bot_payment_review (charge_id TEXT PRIMARY KEY, telegram_id INTEGER NOT NULL, payload TEXT NOT NULL, reason TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS registration_bot_checkout (invoice_id TEXT PRIMARY KEY, query_id TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS registration_bot_payments_owner ON registration_bot_payments(telegram_id,created);
        CREATE TABLE IF NOT EXISTS launcher_config (id INTEGER PRIMARY KEY CHECK(id=1), default_icon TEXT NOT NULL CHECK(default_icon IN ('DEFAULT','VINTAGE','AQUA')));
        INSERT OR IGNORE INTO launcher_config VALUES (1,'DEFAULT');
        CREATE TABLE IF NOT EXISTS registration_bot_users (telegram_id INTEGER PRIMARY KEY, username TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '', first_seen INTEGER NOT NULL DEFAULT 0, last_seen INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS registration_bot_bans (telegram_id INTEGER PRIMARY KEY, banned_at INTEGER NOT NULL, banned_by INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS registration_bot_moderation (id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, actor INTEGER NOT NULL, action TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS ideas_config (id INTEGER PRIMARY KEY CHECK(id=1), owner_id INTEGER NOT NULL DEFAULT 0, link_hash TEXT NOT NULL DEFAULT '', link_expires INTEGER NOT NULL DEFAULT 0);
        INSERT OR IGNORE INTO ideas_config(id) VALUES (1);
        CREATE TABLE IF NOT EXISTS ideas_drafts (telegram_id INTEGER PRIMARY KEY, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS ideas_inbox (id INTEGER PRIMARY KEY AUTOINCREMENT, telegram_id INTEGER NOT NULL, update_id INTEGER NOT NULL UNIQUE, username TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL, delivered INTEGER NOT NULL DEFAULT 0, retry_at INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS ideas_pending ON ideas_inbox(delivered,retry_at,id);
        CREATE INDEX IF NOT EXISTS ideas_author ON ideas_inbox(telegram_id,created);
        CREATE TABLE IF NOT EXISTS registration_bot_orders (id TEXT PRIMARY KEY, telegram_id INTEGER NOT NULL, action TEXT NOT NULL, value INTEGER NOT NULL, rate INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, result TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS registration_bot_daily (number TEXT NOT NULL, day INTEGER NOT NULL, reward INTEGER NOT NULL, PRIMARY KEY(number,day));
        CREATE TABLE IF NOT EXISTS accounts (telegram_id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, code_hash TEXT, expires INTEGER DEFAULT 0, issued INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS referral_codes (number TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS referrals (invitee TEXT PRIMARY KEY, inviter TEXT NOT NULL, created INTEGER NOT NULL, rewarded_at INTEGER NOT NULL DEFAULT 0, reward INTEGER NOT NULL DEFAULT 0, CHECK(invitee<>inviter));
        CREATE INDEX IF NOT EXISTS referrals_inviter ON referrals(inviter,rewarded_at);
        CREATE TABLE IF NOT EXISTS registrations (number TEXT PRIMARY KEY, registered_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, number TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS limits (key TEXT PRIMARY KEY, window INTEGER, count INTEGER);
        CREATE TABLE IF NOT EXISTS profiles (number TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, recipient TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS msg_sender_recipient ON messages(sender,recipient,id);
        CREATE INDEX IF NOT EXISTS msg_recipient_sender ON messages(recipient,sender,id);
        CREATE TABLE IF NOT EXISTS chat_settings (owner TEXT NOT NULL, peer TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner,peer));
        CREATE TABLE IF NOT EXISTS message_tombstones (id INTEGER PRIMARY KEY AUTOINCREMENT, message_id INTEGER NOT NULL, sender TEXT NOT NULL, recipient TEXT NOT NULL, deleted INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS message_tombstones_recipient ON message_tombstones(recipient,id);
        CREATE TABLE IF NOT EXISTS profile_effects (number TEXT PRIMARY KEY, effect TEXT NOT NULL CHECK(effect IN ('none','aurora','gold','neon','ice')));
        CREATE TABLE IF NOT EXISTS hidden_messages (owner TEXT NOT NULL, message_id INTEGER NOT NULL, PRIMARY KEY(owner,message_id));
        CREATE TABLE IF NOT EXISTS read_state (owner TEXT NOT NULL, peer TEXT NOT NULL, last_id INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner,peer));
        CREATE TABLE IF NOT EXISTS message_edits (message_id INTEGER PRIMARY KEY, edited INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS phone_aliases (number TEXT PRIMARY KEY, phone TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS used_phones (phone TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS collectible_login_aliases (owner TEXT PRIMARY KEY, phone TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS collectible_names (username TEXT PRIMARY KEY COLLATE NOCASE, owner TEXT UNIQUE NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS collectible_numbers (phone TEXT PRIMARY KEY, owner TEXT UNIQUE NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS collectible_orders (id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, asset TEXT NOT NULL, stars INTEGER NOT NULL, rate INTEGER NOT NULL, expires INTEGER NOT NULL, result TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS collectible_orders_owner ON collectible_orders(owner,expires);

        CREATE TABLE IF NOT EXISTS presence (number TEXT PRIMARY KEY, last_seen INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS activity_reward_optin (number TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS activity_reward_days (number TEXT NOT NULL,day INTEGER NOT NULL,seconds INTEGER NOT NULL DEFAULT 0,last_seen INTEGER NOT NULL DEFAULT 0,claimed INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(number,day));
        CREATE TABLE IF NOT EXISTS official_posts (request_id TEXT PRIMARY KEY,body TEXT NOT NULL,message_id INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS official_draws (request_id TEXT PRIMARY KEY,day INTEGER NOT NULL,kind TEXT NOT NULL,winner TEXT NOT NULL,gift_id INTEGER NOT NULL,UNIQUE(day,winner));
        CREATE INDEX IF NOT EXISTS msg_incoming_cursor ON messages(recipient,id);
        CREATE TABLE IF NOT EXISTS profile_names (number TEXT PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS room_meta (numeric_id INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT UNIQUE NOT NULL, about TEXT NOT NULL DEFAULT '', mode TEXT NOT NULL DEFAULT 'basic', created INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS profile_details (number TEXT PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE, bio TEXT NOT NULL DEFAULT '');
        CREATE TRIGGER IF NOT EXISTS collectible_name_update BEFORE UPDATE OF username ON profile_details
        WHEN EXISTS(SELECT 1 FROM collectible_names WHERE owner=OLD.number AND username IS NOT NEW.username COLLATE NOCASE)
          OR EXISTS(SELECT 1 FROM collectible_names WHERE username=NEW.username COLLATE NOCASE AND owner<>NEW.number)
        BEGIN SELECT RAISE(ABORT,'Collectible username reserved'); END;
        CREATE TRIGGER IF NOT EXISTS collectible_name_insert BEFORE INSERT ON profile_details
        WHEN EXISTS(SELECT 1 FROM collectible_names WHERE username=NEW.username COLLATE NOCASE AND owner<>NEW.number)
        BEGIN SELECT RAISE(ABORT,'Collectible username reserved'); END;
        CREATE TABLE IF NOT EXISTS reactions (message_id INTEGER NOT NULL, owner TEXT NOT NULL, emoji TEXT NOT NULL, PRIMARY KEY(message_id,owner));
        CREATE TABLE IF NOT EXISTS reaction_changes (id INTEGER PRIMARY KEY AUTOINCREMENT,message_id INTEGER NOT NULL UNIQUE);
        CREATE TRIGGER IF NOT EXISTS clear_reaction_change AFTER DELETE ON messages BEGIN DELETE FROM reaction_changes WHERE message_id=OLD.id; END;
        CREATE TABLE IF NOT EXISTS blocks (owner TEXT NOT NULL, peer TEXT NOT NULL, PRIMARY KEY(owner,peer));
        CREATE TABLE IF NOT EXISTS rooms (id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS room_members (room_id TEXT NOT NULL, number TEXT NOT NULL, PRIMARY KEY(room_id,number));
        CREATE TABLE IF NOT EXISTS room_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT NOT NULL, sender TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS room_history ON room_messages(room_id,id);
        CREATE TABLE IF NOT EXISTS media (id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, mime TEXT NOT NULL, content BLOB NOT NULL, size INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS room_message_media (message_id INTEGER PRIMARY KEY, media_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS room_attachment_orders (sender TEXT NOT NULL, request_id TEXT NOT NULL, message_id INTEGER NOT NULL, signature TEXT NOT NULL, PRIMARY KEY(sender,request_id));
        CREATE TABLE IF NOT EXISTS attachment_details (media_id TEXT PRIMARY KEY, kind TEXT NOT NULL, duration INTEGER NOT NULL DEFAULT 0, width INTEGER NOT NULL DEFAULT 0, height INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS attachment_orders (sender TEXT NOT NULL, request_id TEXT NOT NULL, message_id INTEGER NOT NULL, signature TEXT NOT NULL, PRIMARY KEY(sender,request_id));
        CREATE TABLE IF NOT EXISTS message_media (message_id INTEGER PRIMARY KEY, media_id TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS avatars (number TEXT PRIMARY KEY, media_id TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS premium_subscriptions (number TEXT PRIMARY KEY, months INTEGER NOT NULL, price INTEGER NOT NULL, started INTEGER NOT NULL, paid_months INTEGER NOT NULL, paid_until INTEGER NOT NULL, renew INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS premium_orders (number TEXT NOT NULL, request_id TEXT NOT NULL, months INTEGER NOT NULL, PRIMARY KEY(number,request_id));
        CREATE TABLE IF NOT EXISTS premium_colors (number TEXT PRIMARY KEY, name_color INTEGER NOT NULL DEFAULT -1, profile_color INTEGER NOT NULL DEFAULT -1);
        CREATE TABLE IF NOT EXISTS gram_wallets (number TEXT PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0 CHECK(balance>=0));
        CREATE TABLE IF NOT EXISTS money_config (id INTEGER PRIMARY KEY CHECK(id=1), rate INTEGER NOT NULL CHECK(rate>0));
        INSERT OR IGNORE INTO money_config VALUES (1,100);
        CREATE TABLE IF NOT EXISTS money_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, kind TEXT NOT NULL, gram_delta INTEGER NOT NULL, stars_delta INTEGER NOT NULL, peer TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS money_ledger_number ON money_ledger(number,id);
        CREATE TABLE IF NOT EXISTS money_orders (number TEXT NOT NULL, request_id TEXT NOT NULL, signature TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(number,request_id));
        CREATE TABLE IF NOT EXISTS wallets (number TEXT PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 1000);
        CREATE TABLE IF NOT EXISTS gifts (id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, recipient TEXT NOT NULL, kind TEXT NOT NULL, created INTEGER NOT NULL, serial TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS gift_details (gift_id INTEGER PRIMARY KEY, visible INTEGER NOT NULL DEFAULT 0, anonymous INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS gift_receipts (message_id INTEGER PRIMARY KEY, gift_id INTEGER NOT NULL, price INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS gifts_recipient_id ON gifts(recipient,id);
        CREATE INDEX IF NOT EXISTS gift_receipts_gift_price ON gift_receipts(gift_id,price);
        CREATE INDEX IF NOT EXISTS room_members_number_room ON room_members(number,room_id);
        CREATE TABLE IF NOT EXISTS gift_orders (sender TEXT NOT NULL, request_id TEXT NOT NULL, gift_id INTEGER NOT NULL, PRIMARY KEY(sender,request_id));
        CREATE TABLE IF NOT EXISTS gift_transfers (message_id INTEGER PRIMARY KEY,gift_id INTEGER NOT NULL,sender TEXT NOT NULL,recipient TEXT NOT NULL,request_id TEXT NOT NULL,version INTEGER NOT NULL,title TEXT NOT NULL,sender_name TEXT NOT NULL,recipient_name TEXT NOT NULL,UNIQUE(sender,request_id),UNIQUE(gift_id,version));
        CREATE TABLE IF NOT EXISTS gift_transfer_cards (message_id INTEGER PRIMARY KEY,collectible TEXT NOT NULL,catalog_id INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS catalog_gifts (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT UNIQUE NOT NULL, name TEXT NOT NULL, emoji TEXT NOT NULL DEFAULT '', price INTEGER NOT NULL, supply INTEGER NOT NULL DEFAULT 0, issued INTEGER NOT NULL DEFAULT 0, rarity TEXT NOT NULL DEFAULT 'common', upgrade_enabled INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, art TEXT NOT NULL DEFAULT '', asset TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS gift_art (id TEXT PRIMARY KEY, data BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS gift_numbers (gift_id INTEGER PRIMARY KEY, num INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS gift_upgrades (gift_id INTEGER PRIMARY KEY, kind TEXT NOT NULL, num INTEGER NOT NULL, attributes TEXT NOT NULL, UNIQUE(kind,num));
        CREATE TABLE IF NOT EXISTS upgrade_model_catalog (id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,asset TEXT NOT NULL,name TEXT NOT NULL,permille INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1,UNIQUE(kind,asset));
        CREATE TABLE IF NOT EXISTS upgrade_family_attributes (kind TEXT NOT NULL,category TEXT NOT NULL,attribute_id INTEGER NOT NULL,data TEXT NOT NULL,asset TEXT NOT NULL DEFAULT '',PRIMARY KEY(kind,category,attribute_id));
        CREATE INDEX IF NOT EXISTS upgrade_family_asset ON upgrade_family_attributes(asset);
        CREATE TABLE IF NOT EXISTS user_verifications (number TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, symbol INTEGER NOT NULL, color INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS account_notice_sender (id INTEGER PRIMARY KEY CHECK(id=1), number TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS account_freezes (number TEXT PRIMARY KEY, reason TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_user_actions (id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL, reason TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS admin_user_action_number ON admin_user_actions(number,id);
        CREATE TABLE IF NOT EXISTS admin_user_requests (request_id TEXT PRIMARY KEY, signature TEXT NOT NULL, result TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, kind TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS story_publications (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS story_publications_owner ON story_publications(owner,created);
        CREATE TABLE IF NOT EXISTS story_assets (story_id INTEGER PRIMARY KEY, media_id TEXT NOT NULL, kind TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, duration INTEGER NOT NULL, audience TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS story_orders (owner TEXT NOT NULL, request_id TEXT NOT NULL, signature TEXT NOT NULL, story_id INTEGER NOT NULL, PRIMARY KEY(owner,request_id));
        CREATE TABLE IF NOT EXISTS story_reads (viewer TEXT NOT NULL, owner TEXT NOT NULL, max_id INTEGER NOT NULL, PRIMARY KEY(viewer,owner));
        CREATE TABLE IF NOT EXISTS gift_sales (gift_id INTEGER PRIMARY KEY, owner TEXT NOT NULL, sender TEXT NOT NULL, price INTEGER NOT NULL, proceeds INTEGER NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS stories (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, text TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS story_owner ON stories(owner,created);
        """)
        c.execute("INSERT OR IGNORE INTO room_meta(room_id,mode) SELECT id,CASE WHEN kind='channel' THEN 'channel' ELSE 'basic' END FROM rooms ORDER BY rowid")
        c.execute("INSERT OR IGNORE INTO story_publications SELECT id,owner,created FROM stories")
        seed_catalog(c)
        seed_bot_manager(c)
        seed_account_notice_sender(c)
        seed_community(c)
        seed_upgrade_art(c)

# Stable system room: membership is provisioned on startup and first login.
COMMUNITY_ROOM="000000000000000000000888"
OFFICIAL_ROOM="000000000000000000000889"

def seed_community(c):
    c.execute("BEGIN IMMEDIATE")
    owner=c.execute("SELECT number FROM account_notice_sender WHERE id=1").fetchone()[0]
    c.execute("INSERT OR IGNORE INTO rooms VALUES (?,?,?,?)",(COMMUNITY_ROOM,owner,"Powergram | Общий чат","group"))
    c.execute("INSERT OR IGNORE INTO room_meta(room_id,about,mode,created) VALUES (?,?,?,?)",(COMMUNITY_ROOM,"Общий системный чат всех пользователей Powergram. Участие автоматическое; отправка сообщений добровольная.","channel",int(time.time())))
    # Issued accounts as well as successfully registered accounts are included.
    # This never marks an account registered or triggers referral rewards.
    c.execute("INSERT OR IGNORE INTO rooms VALUES (?,?,?,?)",(OFFICIAL_ROOM,owner,"Powergram | Новости","channel"))
    c.execute("INSERT OR IGNORE INTO room_meta(room_id,about,mode,created) VALUES (?,?,?,?)",(OFFICIAL_ROOM,"Официальные новости, обновления и бесплатные розыгрыши Powergram.","channel",int(time.time())))
    # Rebrand only the two built-in rooms; never modify user-created chats.
    for rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
        c.execute("UPDATE rooms SET title=replace(title,'Toxicgram','Powergram') WHERE id=?",(rid,))
        c.execute("UPDATE room_meta SET about=replace(about,'Toxicgram','Powergram') WHERE room_id=?",(rid,))
    for rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
        c.execute("INSERT OR IGNORE INTO room_members(room_id,number) SELECT ?,number FROM (SELECT number FROM registrations UNION SELECT number FROM accounts)",(rid,))
    if not c.execute("SELECT 1 FROM room_messages WHERE room_id=? LIMIT 1",(OFFICIAL_ROOM,)).fetchone():
        c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(OFFICIAL_ROOM,owner,"Добро пожаловать в официальный канал Powergram! Здесь будут новости и бесплатные розыгрыши.",int(time.time())))
    # Empty rooms may be omitted by clients with a cached dialog list. Publish a single welcome message.
    if not c.execute("SELECT 1 FROM room_messages WHERE room_id=? LIMIT 1",(COMMUNITY_ROOM,)).fetchone():
        c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(COMMUNITY_ROOM,owner,"Добро пожаловать в общий чат Powergram! Здесь могут общаться все зарегистрированные пользователи. Уважайте других участников.",int(time.time())))
    c.commit()

def phone_for(n, prefix=None):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT phone FROM phone_aliases WHERE number=?",(n,)).fetchone()
        if row and (prefix is None or row["phone"].startswith("+888") or row["phone"].startswith(prefix+"000")):
            c.commit()
            return row["phone"]
        prefix=prefix or "+388"
        if prefix not in ("+7","+1","+388"):
            raise ValueError("Unsupported virtual prefix")
        while True:
            phone=prefix+"000"+f"{secrets.randbelow(10000000):07d}"
            if not c.execute("SELECT 1 FROM used_phones WHERE phone=? UNION SELECT 1 FROM phone_aliases WHERE phone=?",(phone,phone)).fetchone():
                break
        if row: c.execute("INSERT OR IGNORE INTO used_phones VALUES (?)",(row["phone"],))
        c.execute("INSERT OR IGNORE INTO used_phones VALUES (?)",(phone,))
        c.execute("INSERT INTO phone_aliases VALUES (?,?) ON CONFLICT(number) DO UPDATE SET phone=excluded.phone",(n,phone))
        c.commit()
        return phone

def collectible_login_alias(n):
    # Legacy APKs cannot enter +888. Reserve a private login-only +7 alias,
    # without changing the public number, profile, owner or internal identity.
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM collectible_numbers WHERE owner=?",(n,)).fetchone():
            return None
        row=c.execute("SELECT phone FROM collectible_login_aliases WHERE owner=?",(n,)).fetchone()
        if row:return row["phone"]
        while True:
            alias="+7000"+f"{secrets.randbelow(10000000):07d}"
            if not c.execute("SELECT 1 FROM used_phones WHERE phone=? UNION SELECT 1 FROM phone_aliases WHERE phone=?",(alias,alias)).fetchone():break
        c.execute("INSERT INTO used_phones VALUES (?)",(alias,))
        c.execute("INSERT INTO collectible_login_aliases VALUES (?,?)",(n,alias))
        c.commit()
        return alias

def normalize_login_number(value):
    try:
        return normalize_number(value)
    except HTTPException:
        compact=re.sub(r"[\s()-]","",value)
        if not re.fullmatch(r"\+7000[0-9]{7}",compact):raise
        with db() as c:
            row=c.execute("SELECT a.owner FROM collectible_login_aliases a JOIN collectible_numbers n ON n.owner=a.owner WHERE a.phone=?",(compact,)).fetchone()
        if not row:raise
        return row["owner"]

def public_profile(n,own=False):
    phone=phone_for(n)
    with db() as c:
        row=c.execute("SELECT name FROM profiles WHERE number=?",(n,)).fetchone()
        details=c.execute("SELECT username,bio FROM profile_details WHERE number=?",(n,)).fetchone()
        avatar=c.execute("SELECT media_id FROM avatars WHERE number=?",(n,)).fetchone()
        names=c.execute("SELECT first_name,last_name FROM profile_names WHERE number=?",(n,)).fetchone()
        gift_count=c.execute("SELECT COUNT(*) FROM gifts g LEFT JOIN gift_details d ON g.id=d.gift_id WHERE g.recipient=? AND NOT EXISTS(SELECT 1 FROM gift_sales sale WHERE sale.gift_id=g.id) AND (?=1 OR d.visible=1)",(n,int(own))).fetchone()[0]
        premium=c.execute("SELECT 1 FROM premium_subscriptions WHERE number=? AND paid_until>?",(n,int(time.time()))).fetchone() is not None
        verification=c.execute("SELECT title,description,symbol,color FROM user_verifications WHERE number=?",(n,)).fetchone()
        is_bot=bool(c.execute("SELECT 1 FROM bots WHERE number=?",(n,)).fetchone())
        rating=gift_rating(c,n)
        effect=c.execute("SELECT effect FROM profile_effects WHERE number=?",(n,)).fetchone()
        colors=c.execute("SELECT name_color,profile_color FROM premium_colors WHERE number=?",(n,)).fetchone() if premium else None
        nft_name=bool(c.execute("SELECT 1 FROM collectible_names WHERE owner=?",(n,)).fetchone())
        nft_phone=bool(c.execute("SELECT 1 FROM collectible_numbers WHERE owner=?",(n,)).fetchone())
    return {"premium_name_color":colors["name_color"] if colors else -1,"premium_profile_color":colors["profile_color"] if colors else -1,"collectible_username":nft_name,"collectible_number":nft_phone,"profile_effect":effect["effect"] if effect else "none","rating":rating,"is_bot":is_bot,"verification":dict(verification) if verification else None,"premium":premium,"first_name":names["first_name"] if names else (row["name"] if row else phone),"last_name":names["last_name"] if names else "","gift_count":gift_count,"avatar":avatar["media_id"] if avatar else "","number":n,"phone":phone,"name":row["name"] if row else phone,"username":(details["username"] or "") if details else "","bio":details["bio"] if details else ""}

def digest(s):
    return hmac.new(PEPPER.encode(), s.encode(), hashlib.sha256).hexdigest()

REFERRAL_REWARD=4000

def referral_stats(tid):
    """Only the owning Telegram bot user may obtain their referral code."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT a.number FROM accounts a WHERE a.telegram_id=? AND NOT EXISTS(SELECT 1 FROM account_freezes f WHERE f.number=a.number)",(tid,)).fetchone()
        if not row:return None
        n=row["number"]
        code=c.execute("SELECT code FROM referral_codes WHERE number=?",(n,)).fetchone()
        if not code:
            while True:
                value=secrets.token_urlsafe(18)
                if c.execute("INSERT OR IGNORE INTO referral_codes(number,code) VALUES (?,?)",(n,value)).rowcount:break
            code={"code":value}
        stats=c.execute("SELECT COUNT(*) AS total,COALESCE(SUM(CASE WHEN rewarded_at>0 THEN 1 ELSE 0 END),0) AS completed,COALESCE(SUM(reward),0) AS earned FROM referrals WHERE inviter=?",(n,)).fetchone()
        wallet=c.execute("SELECT balance FROM wallets WHERE number=?",(n,)).fetchone()
        c.commit()
    return {"code":code["code"],"total":stats["total"],"completed":stats["completed"],"pending":stats["total"]-stats["completed"],"earned":stats["earned"],"balance":wallet["balance"] if wallet else 1000}

def issue(tid,referral_code=None):
    now = int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM accounts WHERE telegram_id=?", (tid,)).fetchone()
        if row and c.execute("SELECT 1 FROM account_freezes WHERE number=?",(row["number"],)).fetchone() and not c.execute("SELECT 1 FROM registrations WHERE number=?",(row["number"],)).fetchone():
            c.rollback()
            return None
        if row and now-row["issued"]<30:
            c.rollback()
            return None
        if row:
            n = row["number"]
        else:
            while True:
                d = f"{secrets.randbelow(100000000):08d}"
                n = f"TG-{d[:4]}-{d[4:]}"
                if not c.execute("SELECT 1 FROM accounts WHERE number=? UNION SELECT 1 FROM bots WHERE number=?", (n,n)).fetchone():
                    break
            c.execute("INSERT INTO accounts(telegram_id,number) VALUES (?,?)", (tid,n))
            for rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
                c.execute("INSERT OR IGNORE INTO room_members(room_id,number) VALUES (?,?)",(rid,n))
            # Only the first bot start can bind an invitation. Existing accounts
            # cannot be attributed retroactively, even after a number change.
            if isinstance(referral_code,str) and re.fullmatch(r"[A-Za-z0-9_-]{24}",referral_code):
                inviter=c.execute("SELECT r.number FROM referral_codes r JOIN accounts a ON a.number=r.number WHERE r.code=? AND a.telegram_id<>? AND NOT EXISTS(SELECT 1 FROM account_freezes f WHERE f.number=r.number)",(referral_code,tid)).fetchone()
                if inviter and inviter["number"]!=n:
                    c.execute("INSERT INTO referrals(invitee,inviter,created) VALUES (?,?,?)",(n,inviter["number"],now))
        code = f"{secrets.randbelow(1000000):06d}"
        c.execute("UPDATE accounts SET code_hash=?,expires=?,issued=?,attempts=0 WHERE telegram_id=?", (digest(n+":"+code),now+300,now,tid))
        c.commit()
        return n,code

def consume(n,code):
    now = int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM accounts WHERE number=?", (n,)).fetchone()
        if not row or (c.execute("SELECT 1 FROM account_freezes WHERE number=?",(n,)).fetchone() and not c.execute("SELECT 1 FROM registrations WHERE number=?",(n,)).fetchone()) or not row["code_hash"] or row["expires"]<=now or row["attempts"]>=5:
            c.rollback()
            return None
        if not hmac.compare_digest(row["code_hash"],digest(n+":"+code)):
            c.execute("UPDATE accounts SET attempts=attempts+1 WHERE number=?", (n,))
            c.commit()
            return None
        token = secrets.token_urlsafe(32)
        c.execute("UPDATE accounts SET code_hash=NULL,expires=0 WHERE number=?", (n,))
        c.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        c.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token),n,now+TTL))
        first=c.execute("INSERT OR IGNORE INTO registrations VALUES (?,?)",(n,now)).rowcount
        for rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
            c.execute("INSERT OR IGNORE INTO room_members(room_id,number) VALUES (?,?)",(rid,n))
        if first:
            ref=c.execute("SELECT inviter FROM referrals WHERE invitee=? AND rewarded_at=0",(n,)).fetchone()
            if ref:
                inviter=ref["inviter"]
                # The successful code verification, ledger entry and wallet credit
                # are one transaction. A repeated login cannot pay again.
                paid=c.execute("UPDATE referrals SET rewarded_at=?,reward=? WHERE invitee=? AND rewarded_at=0",(now,REFERRAL_REWARD,n)).rowcount
                if paid:
                    c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(inviter,))
                    before=c.execute("SELECT balance FROM wallets WHERE number=?",(inviter,)).fetchone()[0]
                    c.execute("UPDATE wallets SET balance=balance+? WHERE number=?",(REFERRAL_REWARD,inviter))
                    c.execute("INSERT INTO admin_user_actions(number,action,detail,reason,created) VALUES (?,?,?,?,?)",(inviter,"referral.reward",json.dumps({"delta":REFERRAL_REWARD,"before":before,"balance":before+REFERRAL_REWARD}),"Первый успешный вход приглашённого",now))
        c.commit()
        return token

def allow(key,maximum=30):
    w = int(time.time())//60
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM limits WHERE window<?", (w-1,))
        c.execute("INSERT INTO limits VALUES (?,?,1) ON CONFLICT(key) DO UPDATE SET count=CASE WHEN window=excluded.window THEN count+1 ELSE 1 END,window=excluded.window", (key,w))
        count = c.execute("SELECT count FROM limits WHERE key=?", (key,)).fetchone()[0]
        c.commit()
        return count<=maximum

def api(method,payload):
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=40) as response:
        return json.load(response)["result"]


def registration_bot_button(text,action):
    return {"text":text,"callback_data":"tg:"+action}

def registration_bot_menu():
    b=registration_bot_button
    return [[b("🛍 Магазин","shop"),b("👤 Профиль","profile")],
            [b("🔐 Мои номера","numbers"),b("✉️ Получить код","code")],
            [b("🎁 Бесплатная рулетка","daily"),b("🔔 Узнать ID","id")],
            [b("🔗 Привязать ID","link"),b("ℹ️ О боте","about")],
            [b("👥 Пригласить друзей","ref")],[b("💡 Предложить идею","idea")]]

def registration_bot_send(tid,text,buttons=None,protect=True):
    if buttons==registration_bot_menu() and registration_bot_is_owner(tid):
        buttons=buttons+[[registration_bot_button("🛡 Управление ботом","mod:list:0")]]
    payload={"chat_id":tid,"text":text,"protect_content":protect}
    if buttons:payload["reply_markup"]={"inline_keyboard":buttons}
    api("sendMessage",payload)

def registration_bot_is_owner(tid):
    with db() as c:
        return bool(c.execute("SELECT 1 FROM ideas_config WHERE id=1 AND owner_id=? AND owner_id>0",(tid,)).fetchone())

def registration_bot_banned(c,tid):
    return bool(c.execute("SELECT 1 FROM registration_bot_bans WHERE telegram_id=?",(tid,)).fetchone())

def registration_bot_track(tid,sender):
    now=int(time.time())
    username=str(sender.get("username") or "")[:64]
    name=" ".join(str(sender.get(k) or "") for k in ("first_name","last_name")).strip()[:150]
    with db() as c:
        c.execute("INSERT INTO registration_bot_users VALUES (?,?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username,author=excluded.author,last_seen=excluded.last_seen",(tid,username,name,now,now))

def registration_bot_mod_require(c,actor):
    if not c.execute("SELECT 1 FROM ideas_config WHERE id=1 AND owner_id=? AND owner_id>0",(actor,)).fetchone():
        raise HTTPException(403,"Bot owner required")

def registration_bot_mod_change(actor,target,banned):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        registration_bot_mod_require(c,actor)
        if target==actor:raise HTTPException(403,"Cannot ban owner")
        if not c.execute("SELECT 1 FROM registration_bot_users WHERE telegram_id=? UNION SELECT 1 FROM accounts WHERE telegram_id=?",(target,target)).fetchone():raise HTTPException(404,"Bot user not found")
        previous=registration_bot_banned(c,target)
        if previous!=banned:
            if banned:
                c.execute("INSERT INTO registration_bot_bans VALUES (?,?,?)",(target,int(time.time()),actor))
                c.execute("DELETE FROM ideas_drafts WHERE telegram_id=?",(target,))
                c.execute("UPDATE accounts SET code_hash=NULL,expires=0,attempts=0 WHERE telegram_id=?",(target,))
            else:
                c.execute("DELETE FROM registration_bot_bans WHERE telegram_id=?",(target,))
            c.execute("INSERT INTO registration_bot_moderation(telegram_id,actor,action,created) VALUES (?,?,?,?)",(target,actor,"ban" if banned else "unban",int(time.time())))
        c.commit()
        return previous!=banned

def registration_bot_mod_action(tid,action):
    b=registration_bot_button
    parts=action.split(":")
    if len(parts)!=3 or parts[0]!="mod" or not parts[2].isdigit() or len(parts[2])>18:raise HTTPException(400,"Invalid moderation action")
    verb,target=parts[1],int(parts[2])
    with db() as c:registration_bot_mod_require(c,tid)
    if verb in ("ban","unban"):
        changed=registration_bot_mod_change(tid,target,verb=="ban")
        if changed:
            try:registration_bot_send(target,"🚫 Ваш доступ к регистрационному боту Powergram заблокирован." if verb=="ban" else "✅ Ваш доступ к регистрационному боту Powergram восстановлен. Отправьте /start.")
            except Exception:pass
        verb="user"
    if verb=="list":
        page=min(target,1000000);size=8
        with db() as c:
            registration_bot_mod_require(c,tid)
            total=c.execute("SELECT COUNT(*) FROM (SELECT telegram_id FROM registration_bot_users UNION SELECT telegram_id FROM accounts)").fetchone()[0]
            banned_count=c.execute("SELECT COUNT(*) FROM registration_bot_bans").fetchone()[0]
            rows=c.execute("""SELECT ids.telegram_id,COALESCE(u.username,'') AS username,COALESCE(u.author,'') AS author,
                 a.number,CASE WHEN b.telegram_id IS NULL THEN 0 ELSE 1 END AS banned
                 FROM (SELECT telegram_id FROM registration_bot_users UNION SELECT telegram_id FROM accounts) ids
                 LEFT JOIN registration_bot_users u ON u.telegram_id=ids.telegram_id LEFT JOIN accounts a ON a.telegram_id=ids.telegram_id
                 LEFT JOIN registration_bot_bans b ON b.telegram_id=ids.telegram_id ORDER BY ids.telegram_id LIMIT ? OFFSET ?""",(size,page*size)).fetchall()
        if page and not rows:return registration_bot_mod_action(tid,"mod:list:0")
        buttons=[]
        for row in rows:
            name=("@"+row["username"] if row["username"] else row["author"] or str(row["telegram_id"]))[:36]
            buttons.append([b(("🚫 " if row["banned"] else "👤 ")+name,"mod:user:"+str(row["telegram_id"]))])
        nav=[]
        if page:nav.append(b("‹ Назад","mod:list:"+str(page-1)))
        if (page+1)*size<total:nav.append(b("Далее ›","mod:list:"+str(page+1)))
        if nav:buttons.append(nav)
        buttons.append([b("🔄 Обновить","mod:list:"+str(page)),b("Главное меню","menu")])
        registration_bot_send(tid,f"🛡 Пользователи бота\n\nВсего: {total}\nЗаблокировано: {banned_count}\nСтраница {page+1} из {max(1,(total+size-1)//size)}\nВыберите пользователя.",buttons);return
    if verb in ("user","askban","askunban"):
        with db() as c:
            registration_bot_mod_require(c,tid)
            row=c.execute("""SELECT ids.telegram_id,COALESCE(u.username,'') AS username,COALESCE(u.author,'') AS author,
                a.number,COALESCE(u.last_seen,0) AS last_seen,CASE WHEN b.telegram_id IS NULL THEN 0 ELSE 1 END AS banned
                FROM (SELECT telegram_id FROM registration_bot_users UNION SELECT telegram_id FROM accounts) ids
                LEFT JOIN registration_bot_users u ON u.telegram_id=ids.telegram_id LEFT JOIN accounts a ON a.telegram_id=ids.telegram_id
                LEFT JOIN registration_bot_bans b ON b.telegram_id=ids.telegram_id WHERE ids.telegram_id=?""",(target,)).fetchone()
        if not row:raise HTTPException(404,"Bot user not found")
        back=[[b("‹ Пользователи","mod:list:0")]]
        if verb in ("askban","askunban"):
            if target==tid:raise HTTPException(403,"Cannot ban owner")
            ban=verb=="askban"
            registration_bot_send(tid,("Заблокировать" if ban else "Разблокировать")+f" пользователя {target}?\nЭто меняет доступ только к боту.",[[b("Подтвердить","mod:"+("ban" if ban else "unban")+":"+str(target))],[b("Отмена","mod:user:"+str(target))]]);return
        last=time.strftime("%d.%m.%Y %H:%M UTC",time.gmtime(row["last_seen"])) if row["last_seen"] else "неизвестно"
        buttons=back
        if target!=tid:buttons=[[b("✅ Разбанить" if row["banned"] else "🚫 Забанить","mod:"+("askunban" if row["banned"] else "askban")+":"+str(target))]]+back
        registration_bot_send(tid,f"👤 {row['author'] or 'Пользователь'}\nTelegram ID: {target}\nUsername: "+("@"+row["username"] if row["username"] else "не указан")+f"\nPowergram ID: {row['number'] or 'нет'}\nПоследнее обращение: {last}\nСтатус: "+("Заблокирован" if row["banned"] else "Активен"),buttons);return
    raise HTTPException(400,"Unknown moderation action")

def registration_bot_account(c,tid):
    return c.execute("SELECT number FROM accounts WHERE telegram_id=?",(tid,)).fetchone()

def registration_bot_code(tid,prefix=None,ref=None):
    result=issue(tid,ref)
    if not result:
        registration_bot_send(tid,"Код пока недоступен. Подождите до 30 секунд или обратитесь к администратору.",registration_bot_menu())
        return
    n,code=result
    phone=phone_for(n,prefix)
    alias=collectible_login_alias(n) if phone.startswith("+888") else None
    fallback=f"\nНомер входа для старых версий APK: {alias}\nNFT-номер остаётся в профиле." if alias else ""
    registration_bot_send(tid,f"Powergram\nВиртуальный номер: {phone}{fallback}\nКод входа: {code}\n\nДействует 5 минут. Никому не передавайте код. Только для Powergram.",registration_bot_menu())

def registration_bot_ref(tid):
    stats=referral_stats(tid)
    if not stats:
        registration_bot_send(tid,"Сначала получите номер и войдите в Powergram.",registration_bot_menu());return
    username=api("getMe",{})["username"]
    registration_bot_send(tid,f"👥 Пригласить друзей\n{REFERRAL_REWARD:,} Power Stars за первый вход друга.\nhttps://t.me/{username}?start=ref_{stats['code']}\n\nПриглашений: {stats['total']}\nЗарегистрировались: {stats['completed']}\nЗаработано: {stats['earned']} ⭐",registration_bot_menu(),False)

def registration_bot_order(tid,action,value):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        account=registration_bot_account(c,tid)
        if not account:raise HTTPException(404,"Account not found")
        n=account["number"];money_active(c,n)
        rate=money_state(c,n)["stars_per_gram"]
        if action=="premium":
            if value not in PREMIUM_PLANS:raise HTTPException(400,"Invalid plan")
            description=f"Power Premium: {value} мес.\nПервый платёж: {PREMIUM_PLANS[value]} Stars. Последующие ежемесячные платежи по условиям плана. Подтвердить?"
        elif action in ("stars_to_gram","gram_to_stars"):
            if value not in (1,5,10):raise HTTPException(400,"Invalid amount")
            description=f"Обмен {value*rate} Stars → {value} Gram?" if action=="stars_to_gram" else f"Обмен {value} Gram → {value*rate} Stars?"
        else:raise HTTPException(400,"Unknown order")
        order=secrets.token_hex(12)
        c.execute("DELETE FROM registration_bot_orders WHERE created<?",(int(time.time())-86400*30,))
        c.execute("INSERT INTO registration_bot_orders(id,telegram_id,action,value,rate,created) VALUES (?,?,?,?,?,?)",(order,tid,action,value,rate,int(time.time())))
        c.commit()
    registration_bot_send(tid,description,[[registration_bot_button("Подтвердить","confirm:"+order)],[registration_bot_button("Отмена","shop")]])

def registration_bot_confirm(tid,order):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM registration_bot_orders WHERE id=? AND telegram_id=?",(order,tid)).fetchone()
        if not row:raise HTTPException(404,"Order not found")
        if row["result"]:return row["result"]
        now=int(time.time())
        if row["created"]+300<now:raise HTTPException(410,"Order expired")
        account=registration_bot_account(c,tid)
        if not account:raise HTTPException(404,"Account not found")
        n=account["number"];money_active(c,n)
        kind=row["action"];value=row["value"]
        if kind=="premium":
            if premium_status(c,n)["active"]:raise HTTPException(409,"Premium already active")
            price=PREMIUM_PLANS[value]
            money_change(c,n,0,-price,"bot_premium")
            c.execute("INSERT OR REPLACE INTO premium_subscriptions VALUES (?,?,?,?,?,?,?)",(n,value,price,now,1,premium_boundary(now,1),int(value>1)))
            result="✅ Power Premium активирован."
        elif kind in ("stars_to_gram","gram_to_stars"):
            rate=money_state(c,n)["stars_per_gram"]
            if rate!=row["rate"]:raise HTTPException(412,"Exchange rate changed")
            sign=1 if kind=="stars_to_gram" else -1
            money_change(c,n,sign*value*1000,-sign*value*rate,kind)
            result="✅ Обмен выполнен."
        else:raise HTTPException(400,"Unknown order")
        state=money_state(c,n)
        result+=f"\nБаланс: {state['stars']} ⭐ · {state['gram_milli']/1000:g} Gram."
        c.execute("UPDATE registration_bot_orders SET result=? WHERE id=?",(result,order))
        c.commit()
        return result

def registration_bot_daily(tid):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        account=registration_bot_account(c,tid)
        if not account:raise HTTPException(404,"Account not found")
        n=account["number"];money_active(c,n)
        day=int(time.time())//86400
        prior=c.execute("SELECT reward FROM registration_bot_daily WHERE number=? AND day=?",(n,day)).fetchone()
        if prior:return f"Сегодня бонус уже получен: {prior['reward']} ⭐. Новый доступен завтра (UTC)."
        reward=secrets.choice((5,10,15,25,50))
        money_change(c,n,0,reward,"daily_bonus")
        c.execute("INSERT INTO registration_bot_daily VALUES (?,?,?)",(n,day,reward))
        c.commit()
        return f"🎉 Ваш бесплатный ежедневный бонус: {reward} Power Stars!\nБез ставок, оплаты и вывода денег."

# Telegram XTR purchases are independent from the internal exchange rate.
TOPUP_PACKS=(1,5,10,25,50,100)
TOPUP_STARS_PER_XTR=500
TOPUP_GRAM_MILLI_PER_XTR=5000

def registration_topup_invoice(tid,kind,xtr):
    if kind not in ("stars","gram") or type(xtr) is not int or xtr not in TOPUP_PACKS:raise HTTPException(400,"Invalid package")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        account=registration_bot_account(c,tid)
        if not account:raise HTTPException(404,"Account not found")
        n=account["number"];money_active(c,n)
        stars=xtr*TOPUP_STARS_PER_XTR if kind=="stars" else 0
        gram=xtr*TOPUP_GRAM_MILLI_PER_XTR if kind=="gram" else 0
        invoice=secrets.token_hex(16)
        c.execute("INSERT INTO registration_bot_payments(id,telegram_id,number,currency_kind,xtr,toxic_stars,gram_milli,created) VALUES (?,?,?,?,?,?,?,?)",(invoice,tid,n,kind,xtr,stars,gram,int(time.time())))
        c.commit()
    title=f"{stars} Power Stars" if stars else f"{gram//1000} Power Gram"
    api("sendInvoice",{"chat_id":tid,"title":title,"description":f"Пополнение виртуального баланса Powergram ({n}). {xtr} Telegram Stars. Без вывода реальных денег.","payload":"topup:"+invoice,"provider_token":"","currency":"XTR","prices":[{"label":title,"amount":xtr}]})

def registration_topup_match(c,tid,payment):
    payload=payment.get("invoice_payload","")
    if not isinstance(payload,str) or not re.fullmatch(r"topup:[a-f0-9]{32}",payload):raise HTTPException(400,"Invalid invoice")
    row=c.execute("SELECT * FROM registration_bot_payments WHERE id=? AND telegram_id=?",(payload[6:],tid)).fetchone()
    if not row or payment.get("currency")!="XTR" or type(payment.get("total_amount")) is not int or payment["total_amount"]!=row["xtr"]:raise HTTPException(400,"Invalid payment amount or owner")
    return row

def registration_topup_precheckout(tid,payment):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=registration_topup_match(c,tid,payment)
        prior=c.execute("SELECT query_id FROM registration_bot_checkout WHERE invoice_id=?",(row["id"],)).fetchone()
        if prior and prior["query_id"]==payment.get("id") and not row["paid_at"]:return
        if registration_bot_banned(c,tid):raise HTTPException(403,"Bot banned")
        if row["paid_at"] or row["checkout_at"] or row["created"]+1800<int(time.time()):raise HTTPException(410,"Invoice expired or already used")
        account=registration_bot_account(c,tid)
        if not account or account["number"]!=row["number"]:raise HTTPException(403,"Account changed")
        money_active(c,row["number"])
        state=money_state(c,row["number"])
        if state["stars"]+row["toxic_stars"]>1000000000 or state["gram_milli"]+row["gram_milli"]>MONEY_MAX:raise HTTPException(409,"Wallet limit")
        c.execute("UPDATE registration_bot_payments SET checkout_at=? WHERE id=?",(int(time.time()),row["id"]))
        c.execute("INSERT INTO registration_bot_checkout VALUES (?,?)",(row["id"],payment["id"]))
        c.commit()

def registration_topup_success(tid,payment):
    charge=payment.get("telegram_payment_charge_id")
    if not isinstance(charge,str) or not 1<=len(charge)<=256:raise HTTPException(400,"Invalid charge")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=registration_topup_match(c,tid,payment)
        if row["charge_id"]==charge and row["paid_at"]:return None
        if row["paid_at"] or not row["checkout_at"]:raise HTTPException(409,"Payment needs review")
        if c.execute("SELECT 1 FROM registration_bot_payments WHERE charge_id=?",(charge,)).fetchone():raise HTTPException(409,"Duplicate charge")
        # A paid purchase must be honored even if frozen after checkout.
        money_change(c,row["number"],row["gram_milli"],row["toxic_stars"],"telegram_xtr_topup")
        c.execute("UPDATE registration_bot_payments SET charge_id=?,paid_at=? WHERE id=?",(charge,int(time.time()),row["id"]))
        state=money_state(c,row["number"])
        c.commit()
        credited=f"{row['toxic_stars']} Power Stars" if row["toxic_stars"] else f"{row['gram_milli']//1000} Power Gram"
        return f"✅ Оплата получена!\nНачислено: {credited}\nБаланс: {state['stars']} Power Stars · {state['gram_milli']/1000:g} Gram.\nЗаказ: {row['id']}"

def registration_payment_support(tid):
    with db() as c:
        rows=c.execute("SELECT id,xtr,toxic_stars,gram_milli,paid_at FROM registration_bot_payments WHERE telegram_id=? ORDER BY created DESC LIMIT 5",(tid,)).fetchall()
    lines=[f"{r['id']} · {r['xtr']} XTR · "+("зачислено" if r["paid_at"] else "нет подтверждения") for r in rows]
    registration_bot_send(tid,"Поддержка платежей Powergram\nПри проблеме передайте администратору номер заказа из списка ниже. Не отправляйте коды входа.\n\n"+("\n".join(lines) or "Заказов нет."),[[registration_bot_button("‹ Магазин","shop")]])

def ideas_create_link(c):
    token=secrets.token_urlsafe(24)
    c.execute("UPDATE ideas_config SET link_hash=?,link_expires=? WHERE id=1",(digest("ideas:"+token),int(time.time())+600))
    return token

def ideas_link(tid,token):
    if not re.fullmatch(r"[A-Za-z0-9_-]{32}",token):return False
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        cfg=c.execute("SELECT * FROM ideas_config WHERE id=1").fetchone()
        if not cfg["link_hash"] or cfg["link_expires"]<int(time.time()) or not hmac.compare_digest(cfg["link_hash"],digest("ideas:"+token)):
            return False
        c.execute("UPDATE ideas_config SET owner_id=?,link_hash='',link_expires=0 WHERE id=1",(tid,))
        c.execute("DELETE FROM registration_bot_bans WHERE telegram_id=?",(tid,))
        c.commit()
        return True

def ideas_begin(tid):
    with db() as c:
        c.execute("INSERT INTO ideas_drafts VALUES (?,?) ON CONFLICT(telegram_id) DO UPDATE SET expires=excluded.expires",(tid,int(time.time())+900))
    registration_bot_send(tid,"💡 Предложить идею\n\nНапишите, что стоит добавить или улучшить в Powergram. Ваш текст, имя, username и Telegram ID будут переданы владельцу проекта.\nНе отправляйте пароли, коды входа и личные данные. До 2000 символов.",[[registration_bot_button("Отмена","idea_cancel")]])

def ideas_cancel(tid):
    with db() as c:c.execute("DELETE FROM ideas_drafts WHERE telegram_id=?",(tid,))

def ideas_submit(tid,sender,update_id,value):
    now=int(time.time());value=value.strip()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT id FROM ideas_inbox WHERE update_id=? AND telegram_id=?",(update_id,tid)).fetchone()
        if old:return "✅ Предложение уже принято."
        draft=c.execute("SELECT expires FROM ideas_drafts WHERE telegram_id=?",(tid,)).fetchone()
        if not draft:return None
        if draft["expires"]<now:
            c.execute("DELETE FROM ideas_drafts WHERE telegram_id=?",(tid,));c.commit()
            return "Время ожидания истекло. Нажмите «Предложить идею» снова."
        if not value or len(value)>2000:return "Напишите текстовое предложение длиной от 1 до 2000 символов или нажмите «Отмена»."
        if c.execute("SELECT COUNT(*) FROM ideas_inbox WHERE telegram_id=? AND created>?",(tid,now-86400)).fetchone()[0]>=5:
            return "Можно отправить не более 5 предложений за 24 часа."
        if c.execute("SELECT COUNT(*) FROM ideas_inbox WHERE delivered=0").fetchone()[0]>=5000:
            return "Предложка временно переполнена. Попробуйте позже."
        name=" ".join(str(sender.get(k,"")) for k in ("first_name","last_name")).strip()[:150]
        username=str(sender.get("username",""))[:64]
        cur=c.execute("INSERT INTO ideas_inbox(telegram_id,update_id,username,author,body,created) VALUES (?,?,?,?,?,?)",(tid,update_id,username,name,value,now))
        number=cur.lastrowid
        c.execute("DELETE FROM ideas_drafts WHERE telegram_id=?",(tid,));c.commit()
        return f"✅ Предложение №{number} принято и поставлено в очередь доставки владельцу. Спасибо за идею!"

def ideas_deliver_once():
    with db() as c:
        owner=c.execute("SELECT owner_id FROM ideas_config WHERE id=1").fetchone()[0]
        if not owner:return False
        row=c.execute("SELECT * FROM ideas_inbox WHERE delivered=0 AND retry_at<=? ORDER BY id LIMIT 1",(int(time.time()),)).fetchone()
    if not row:return False
    name=row["author"] or "Без имени"
    username="@"+row["username"] if row["username"] else "не указан"
    message=f"💡 Новое предложение #{row['id']}\n\nАвтор: {name}\nUsername: {username}\nTelegram ID: {row['telegram_id']}\n\n{row['body']}"
    try:
        registration_bot_send(owner,message)
    except Exception:
        with db() as c:c.execute("UPDATE ideas_inbox SET retry_at=? WHERE id=? AND delivered=0",(int(time.time())+60,row["id"]))
        return False
    with db() as c:c.execute("UPDATE ideas_inbox SET delivered=? WHERE id=?",(int(time.time()),row["id"]))
    return True

def ideas_worker(stop):
    while not stop.is_set():
        try:
            sent=ideas_deliver_once()
            stop.wait(1 if sent else 5)
        except Exception:
            print("Ideas delivery check failed",flush=True)
            stop.wait(10)

def registration_bot_action(tid,action):
    b=registration_bot_button
    back=[[b("‹ Главное меню","menu")]]
    if action.startswith("mod:"):registration_bot_mod_action(tid,action);return
    if action=="idea":ideas_begin(tid);return
    if action=="idea_cancel":ideas_cancel(tid);registration_bot_send(tid,"Отправка отменена.",registration_bot_menu());return
    if action=="menu":
        registration_bot_send(tid,"✨ Powergram\n\nДобро пожаловать в центр аккаунта.\n\n🛍 Магазин — Stars, Gram и Power Premium\n🔐 Мои номера — доступ к регистрации\n👤 Профиль — баланс, подписка и история операций",registration_bot_menu());return
    if action=="code":registration_bot_code(tid);return
    if action=="ref":registration_bot_ref(tid);return
    if action.startswith("prefix:"):
        prefix=action.split(":",1)[1]
        if prefix not in ("+7","+1","+388"):raise HTTPException(400,"Invalid prefix")
        with db() as c:
            account=registration_bot_account(c,tid)
            if account and c.execute("SELECT 1 FROM account_freezes WHERE number=?",(account["number"],)).fetchone():raise HTTPException(403,"Unavailable")
        registration_bot_code(tid,prefix);return
    if action=="about":
        registration_bot_send(tid,"Powergram — независимый мессенджер. Номера виртуальные, Stars и Gram — внутренние единицы без вывода реальных денег. Не передавайте коды входа.",back);return
    if action=="shop":
        registration_bot_send(tid,"🛍 Магазин Powergram\n\n1 Telegram Star = 500 Power Stars или 5 Power Gram.\nВнутренняя валюта без вывода реальных денег.",[[b("⭐ Купить Power Stars","topup:stars"),b("💎 Купить Power Gram","topup:gram")],[b("Обмен валют","exchange"),b("🌟 Power Premium","premium")],[b("NFT-имена","names"),b("Значки","badges")],[b("Поддержка платежей","paysupport")]]+back);return
    if action=="paysupport":registration_payment_support(tid);return
    if action=="exchange":
        registration_bot_send(tid,"Обмен внутренних валют",[[b("Stars → Gram","gram"),b("Gram → Stars","stars")],[b("‹ Магазин","shop")]]);return
    if action in ("topup:stars","topup:gram"):
        kind=action.split(":")[1]
        rows=[[b(f"{v*500:,} Power Stars · {v} ⭐ Telegram" if kind=="stars" else f"{v*5} Power Gram · {v} ⭐ Telegram",f"pay:{kind}:{v}")] for v in TOPUP_PACKS]
        registration_bot_send(tid,"Выберите пакет. Оплата настоящими Telegram Stars. Начисление после подтверждения платежа.",rows+[[b("‹ Магазин","shop")]]);return
    if action.startswith("pay:"):
        parts=action.split(":")
        if len(parts)!=3 or not parts[2].isdigit() or len(parts[2])>3:raise HTTPException(400,"Invalid package")
        registration_topup_invoice(tid,parts[1],int(parts[2]));return
    if action in ("stars","gram"):
        direction="gram_to_stars" if action=="stars" else "stars_to_gram"
        with db() as c:rate=c.execute("SELECT rate FROM money_config WHERE id=1").fetchone()[0]
        registration_bot_send(tid,f"Курс: 1 Gram = {rate} Stars.\nВыберите объём обмена.",[[b(f"{v} Gram · {v*rate} ⭐",direction+":"+str(v))] for v in (1,5,10)]+[[b("‹ Магазин","shop")]]);return
    if action=="premium":
        registration_bot_send(tid,"🌟 Power Premium\nПлатёж ежемесячный. Истории без недельного лимита.\nВыберите план.",[[b(f"{v} мес. · {p} ⭐/мес.","premium:"+str(v))] for v,p in PREMIUM_PLANS.items()]+[[b("‹ Магазин","shop")]]);return
    if action in ("names","badges"):
        registration_bot_send(tid,"Покупка NFT-имён пока не подключена." if action=="names" else "Значки верификации назначаются администрацией. Покупка значков пока не подключена.",[[b("‹ Магазин","shop")]]);return
    if action.startswith("confirm:"):
        registration_bot_send(tid,registration_bot_confirm(tid,action.split(":",1)[1]),registration_bot_menu());return
    if action.split(":")[0] in ("premium","stars_to_gram","gram_to_stars") and ":" in action:
        kind,value=action.split(":",1)
        if not value.isdigit() or len(value)>2:raise HTTPException(400,"Invalid order")
        registration_bot_order(tid,kind,int(value));return
    if action=="daily":
        registration_bot_send(tid,registration_bot_daily(tid),back);return
    with db() as c:
        account=registration_bot_account(c,tid)
        if not account:
            registration_bot_send(tid,(f"Ваш Telegram ID: {tid}\n" if action in ("id","link") else "")+"У вас пока нет номера Powergram.",[[b("Получить номер и код","code")]]+back);return
        n=account["number"]
        state=money_state(c,n);premium=premium_status(c,n)
        registered=bool(c.execute("SELECT 1 FROM registrations WHERE number=?",(n,)).fetchone())
        frozen=bool(c.execute("SELECT 1 FROM account_freezes WHERE number=?",(n,)).fetchone())
        operations=c.execute("SELECT kind,gram_delta,stars_delta FROM money_ledger WHERE number=? ORDER BY id DESC LIMIT 5",(n,)).fetchall()
    if action=="numbers":
        registration_bot_send(tid,f"🔐 Мои номера\n{phone_for(n)}\nВнутренний ID: {n}\n\nНомер виртуальный, не SIM-карта.",[[b("Получить код","code")],[b("+7","prefix:+7"),b("+1","prefix:+1"),b("+388","prefix:+388")]]+back);return
    if action=="id":
        registration_bot_send(tid,f"Ваш Telegram ID: {tid}\nPowergram ID: {n}",back);return
    if action=="link":
        registration_bot_send(tid,f"🔗 Ваш Telegram ID {tid} уже привязан к вашему аккаунту {n}.\nДля безопасности привязать чужой ID или перенести аккаунт через бота нельзя.",back);return
    if action=="profile":
        profile=public_profile(n,own=True)
        history="\n".join(f"• {x['kind']}: {x['stars_delta']:+d} ⭐ / {x['gram_delta']/1000:+g} Gram" for x in operations) or "Пока нет операций"
        registration_bot_send(tid,f"👤 Профиль Powergram\n{profile['name']}\nID: {n}\nСтатус: {'Заморожен' if frozen else 'Активен' if registered else 'Ожидает регистрации'}\nStars: {state['stars']} ⭐\nGram: {state['gram_milli']/1000:g} 💎\nPremium: {'Активен' if premium['active'] else 'Нет'}\nПодарков: {profile['gift_count']}\n\nПоследние операции:\n{history}",back);return
    registration_bot_send(tid,"Выберите раздел.",registration_bot_menu())

def poll(stop):
    offset=0
    # Change the existing Telegram bot's display name, not its username or token.
    for method, payload in (
        ("setMyName", {"name":"Powergram"}),
        ("setMyDescription", {"description":"Powergram — регистрация, управление аккаунтом, подарки и поддержка."}),
        ("setMyShortDescription", {"short_description":"Официальный регистрационный бот Powergram"}),
    ):
        try:
            api(method,payload)
        except Exception as exc:
            print("Powergram bot metadata update failed:",method,type(exc).__name__,flush=True)
    try:
        api("setMyCommands",{"commands":[{"command":"start","description":"Главное меню"},{"command":"code","description":"Получить код входа"},{"command":"number","description":"Мои номера"},{"command":"profile","description":"Мой профиль"},{"command":"shop","description":"Магазин"},{"command":"ref","description":"Пригласить друзей"},{"command":"paysupport","description":"Поддержка платежей"},{"command":"idea","description":"Предложить идею"}]})
    except Exception:pass
    while not stop.is_set():
        try:
            for u in api("getUpdates",{"offset":offset,"timeout":25,"allowed_updates":["message","callback_query","pre_checkout_query"]}):
                # Payment events are handled before the generic rate limiter. A
                # failed DB transaction must not acknowledge a paid update.
                pre=u.get("pre_checkout_query")
                if pre:
                    try:
                        registration_topup_precheckout(pre["from"]["id"],pre)
                    except HTTPException:
                        api("answerPreCheckoutQuery",{"pre_checkout_query_id":pre["id"],"ok":False,"error_message":"Заказ недоступен. Создайте новый счёт в магазине."})
                    else:
                        api("answerPreCheckoutQuery",{"pre_checkout_query_id":pre["id"],"ok":True})
                    offset=u["update_id"]+1
                    continue
                paid=u.get("message",{}).get("successful_payment")
                if paid:
                    msg=u["message"];payer=msg.get("from",{}).get("id")
                    if not payer or msg.get("chat",{}).get("type")!="private" or msg["chat"].get("id")!=payer:raise RuntimeError("Unexpected payment sender")
                    try:
                        result=registration_topup_success(payer,paid)
                    except HTTPException as e:
                        # Preserve a paid but uncreditable update for operator review.
                        # Never discard it or block the entire bot on a permanent mismatch.
                        with db() as c:
                            key=paid.get("telegram_payment_charge_id") or "update:"+str(u["update_id"])
                            c.execute("INSERT OR IGNORE INTO registration_bot_payment_review VALUES (?,?,?,?,?)",(key,payer,json.dumps(paid),str(e.detail),int(time.time())))
                        result="Платёж получен, но требуется проверка. Не оплачивайте повторно. Откройте /paysupport."
                    offset=u["update_id"]+1
                    if result:
                        try:registration_bot_send(payer,result,registration_bot_menu())
                        except Exception:print("Topup receipt delivery failed.",flush=True)
                    continue
                offset=u["update_id"]+1
                callback=u.get("callback_query")
                m=callback.get("message",{}) if callback else u.get("message",{})
                sender=callback.get("from",{}) if callback else m.get("from",{})
                tid=sender.get("id")
                chat=m.get("chat",{})
                if not tid or chat.get("type")!="private" or chat.get("id")!=tid:continue
                if callback:
                    try:api("answerCallbackQuery",{"callback_query_id":callback["id"]})
                    except Exception:pass
                if not allow("registration-menu:"+str(tid),40):continue
                try:
                    registration_bot_track(tid,sender)
                    raw_command=m.get("text","").strip().split(maxsplit=1)
                    command_name=raw_command[0].split("@")[0].lower() if raw_command and not callback else ""
                    with db() as c:banned=registration_bot_banned(c,tid)
                    support=command_name=="/paysupport" or bool(callback and callback.get("data")=="tg:paysupport")
                    if banned and command_name!="/ideas_link" and not support:
                        if allow("bot-ban-notice:"+str(tid),5):registration_bot_send(tid,"🚫 Ваш доступ к боту Powergram заблокирован. Для вопросов об оплате используйте /paysupport.")
                        continue
                    if callback:
                        data=callback.get("data","")
                        if data.startswith("tg:"):
                            if data[3:]!="idea":ideas_cancel(tid)
                            registration_bot_action(tid,data[3:])
                        continue
                    cmd=m.get("text","").strip().split(maxsplit=1)
                    command=cmd[0].split("@")[0].lower() if cmd else ""
                    if command=="/ideas_link":
                        ideas_cancel(tid)
                        ok=len(cmd)==2 and ideas_link(tid,cmd[1])
                        registration_bot_send(tid,"✅ Этот чат привязан для получения предложений." if ok else "Код недействителен или истёк.",registration_bot_menu());continue
                    if command=="/cancel":
                        ideas_cancel(tid);registration_bot_send(tid,"Отправка отменена.",registration_bot_menu());continue
                    if not command.startswith("/"):
                        result=ideas_submit(tid,sender,u["update_id"],m.get("text",""))
                        if result is not None:
                            registration_bot_send(tid,result,registration_bot_menu() if result.startswith("✅") else [[registration_bot_button("Отмена","idea_cancel")]]);continue
                    else:ideas_cancel(tid)
                    if command=="/start":
                        ref=cmd[1][4:] if len(cmd)==2 and cmd[1].startswith("ref_") else None
                        with db() as c:exists=registration_bot_account(c,tid)
                        if not exists:registration_bot_code(tid,ref=ref)
                        registration_bot_action(tid,"menu")
                    elif command=="/number" and len(cmd)==2 and cmd[1] in ("+7","+1","+388"):
                        registration_bot_action(tid,"prefix:"+cmd[1])
                    else:
                        action={"/code":"code","/number":"numbers","/profile":"profile","/shop":"shop","/ref":"ref","/referral":"ref","/referrals":"ref","/invite":"ref","/id":"id","/link":"link","/daily":"daily","/paysupport":"paysupport","/idea":"idea","/admin":"mod:list:0","/users":"mod:list:0"}.get(command,"menu")
                        registration_bot_action(tid,action)
                except HTTPException as e:
                    message={403:"Операция недоступна: аккаунт ограничен.",404:"Сначала получите номер и войдите в Powergram.",409:"Недостаточно средств, либо Premium уже активен.",410:"Срок подтверждения истёк. Создайте новый заказ.",412:"Курс изменился. Создайте новый заказ."}.get(e.status_code,"Операция недоступна.")
                    registration_bot_send(tid,message,registration_bot_menu())
                except Exception:
                    print("Registration bot action failed.",flush=True)
        except Exception:
            print("Bot polling failed; retrying.",flush=True)
            stop.wait(5)

@asynccontextmanager
async def lifespan(app):
    if len(PEPPER)<32:
        raise RuntimeError("AUTH_SECRET must have at least 32 characters")
    init()
    stop=threading.Event()
    threading.Thread(target=premium_worker,args=(stop,),daemon=True).start()
    if TOKEN:
        threading.Thread(target=poll,args=(stop,),daemon=True).start()
        threading.Thread(target=ideas_worker,args=(stop,),daemon=True).start()
    yield
    stop.set()

# Toxic Shield: bounded, process-local admission control before database access.
# Do not trust arbitrary forwarding headers here; use the ASGI peer supplied by
# the correctly configured hosting proxy. Existing account limits remain active.
# Process-local protection; edge filtering is still required for volumetric DDoS.
class ToxicShield:
    def __init__(self, app):
        from collections import OrderedDict, Counter
        self.app = app
        self.clients = OrderedDict()
        self.inflight = 0
        self.uploads = 0
        self.global_tokens = 600.0
        self.global_updated = time.monotonic()
        self.rejected = Counter()
        self.accepted = 0
        self.started_at = time.time()
        shield_instances.append(self)

    def snapshot(self):
        return {"version":"2.0","accepted":self.accepted,
                "rejected":dict(self.rejected),"inflight":self.inflight,
                "uploads":self.uploads,"tracked_peers":len(self.clients),
                "uptime_seconds":int(time.time()-self.started_at),
                "pressure":self.inflight>=40 or self.global_tokens<60}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        from starlette.responses import JSONResponse
        import asyncio
        path = scope.get("path", "")
        method = scope.get("method", "")
        is_bot = path.startswith("/bot/")
        async def reject(status, detail):
            self.rejected[str(status)] += 1
            headers = {"Retry-After":"2"} if status in (429,503) else {}
            payload = {"ok":False,"error_code":status,"description":detail} if is_bot else {"detail":detail}
            await JSONResponse(payload,status_code=status,headers=headers)(scope,receive,send)

        if path == "/health" and method == "GET":
            return await self.app(scope,receive,send)
        if len(path)>4096 or len(scope.get("query_string",b""))>16384:
            return await reject(414,"Request URI too large")
        headers = scope.get("headers",())
        if len(headers)>100 or sum(len(k)+len(v) for k,v in headers)>32768:
            return await reject(431,"Request headers too large")
        is_upload = method in ("POST","PUT","PATCH") and (
            is_bot or path.endswith("/attachments") or path == "/v1/avatar"
            or path == "/v1/stories/media" or path == "/v1/admin/art")
        body_limit = MAX_MEDIA*2 if is_bot else MAX_MEDIA if is_upload else 2*1024*1024
        if path == "/v1/avatar": body_limit=512*1024
        if path == "/v1/admin/art": body_limit=256*1024
        lengths = [v for k,v in headers if k==b"content-length"]
        if lengths:
            if len(lengths)!=1 or not lengths[0].isdigit() or len(lengths[0])>12:
                return await reject(400,"Invalid content length")
            if int(lengths[0])>body_limit:
                return await reject(413,"Request too large")
        if lengths and any(k==b"transfer-encoding" for k,v in headers):
            return await reject(400,"Ambiguous request framing")
        # Preserve capacity for ordinary traffic while limiting expensive uploads.
        if self.inflight>=64 or (is_upload and self.uploads>=2):
            return await reject(503,"Server busy, try again")
        now=time.monotonic()
        self.global_tokens=min(600.0,self.global_tokens+(now-self.global_updated)*100)
        self.global_updated=now
        if self.global_tokens<1:
            return await reject(429,"Too many requests")
        # Never trust caller-supplied forwarding headers. Shared proxy/NAT peers
        # must not receive automatic hard bans.
        peer=scope.get("client")
        key=peer[0] if peer else "unknown"
        tokens,updated=self.clients.pop(key,(180.0,now))
        pressured=self.inflight>=40 or self.global_tokens<60
        rate=15 if pressured else 30
        tokens=min(180.0,tokens+(now-updated)*rate)
        cost=3 if is_upload else 1
        self.clients[key]=(max(0,tokens-cost) if tokens>=cost else tokens,now)
        while len(self.clients)>4096:
            self.clients.popitem(last=False)
        if tokens<cost:
            return await reject(429,"Too many requests")
        self.global_tokens-=1
        self.inflight+=1
        self.accepted+=1
        if is_upload: self.uploads+=1
        received=0
        started=False
        body_done=False
        deadline=now+(120 if is_upload else 15)

        async def limited_receive():
            nonlocal received,body_done
            if body_done:
                return await receive()
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise HTTPException(408,"Request body timeout")
            try:
                message=await asyncio.wait_for(receive(),timeout=min(remaining,20 if is_upload else 10))
            except asyncio.TimeoutError:
                raise HTTPException(408,"Request body timeout")
            if message["type"]=="http.request":
                received+=len(message.get("body",b""))
                if received>body_limit:
                    raise HTTPException(413,"Request too large")
                body_done=not message.get("more_body",False)
            return message

        async def tracked_send(message):
            nonlocal started
            if message["type"]=="http.response.start":
                started=True
                status=message.get("status",200)
                if status in (408,413,429,503):
                    self.rejected[str(status)]+=1
            await send(message)

        try:
            await self.app(scope,limited_receive,tracked_send)
        except HTTPException as exc:
            if started: raise
            await reject(exc.status_code,str(exc.detail))
        finally:
            self.inflight-=1
            if is_upload: self.uploads-=1

shield_instances=[]
app=FastAPI(title="Powergram Auth",lifespan=lifespan)
app.add_middleware(ToxicShield)
class Login(BaseModel):
    number:str=Field(max_length=40)
    code:str=Field(max_length=16)

@app.get("/health")
def health():
    return {"status":"ok","bot_configured":bool(TOKEN)}

@app.post("/v1/auth/verify")
def verify(body:Login,request:Request):
    if not allow("ip:"+(request.client.host if request.client else "unknown")):
        raise HTTPException(429,"Too many requests")
    try:
        n=normalize_login_number(body.number)
    except HTTPException:
        raise HTTPException(401,"Invalid or expired credentials")
    code=body.code.strip().replace(" ","")
    if not re.fullmatch(r"[0-9]{6}",code):
        raise HTTPException(401,"Invalid or expired credentials")
    token=consume(n,code)
    if not token:
        raise HTTPException(401,"Invalid or expired credentials")
    return {"access_token":token,"token_type":"bearer","expires_in":TTL,"number":n,"phone":phone_for(n)}

def session(request):
    scheme,_,token=request.headers.get("Authorization","").partition(" ")
    if scheme.lower()!="bearer" or not token or len(token)>128:
        raise HTTPException(401,"Unauthorized")
    key=digest(token)
    with db() as c:
        row=c.execute("SELECT s.number,f.created AS frozen_since FROM sessions s LEFT JOIN account_freezes f ON f.number=s.number WHERE s.token_hash=? AND s.expires>?",(key,int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401,"Unauthorized")
    if row["frozen_since"] is not None:
        path=request.url.path
        readable=path in ("/v1/me","/v1/profile","/v1/sync","/v1/chats","/v1/rooms","/v1/rooms/sync","/v1/premium","/v1/account/status","/v1/money","/v1/money/history","/v1/stories","/v1/stories/quota") or path.startswith(("/v1/users/","/v1/chats/","/v1/media/","/v1/rooms/"))
        if not (request.method=="GET" and readable) and not (request.method=="POST" and path=="/v1/auth/logout"):
            raise HTTPException(403,"ACCOUNT_FROZEN")
    return key,row["number"]

@app.get("/v1/me")
def me(request:Request):
    _,n=session(request)
    result=public_profile(n,own=True)
    with db() as c: result["account_freeze"]=freeze_status(c,n)
    return result

@app.get("/v1/account/status")
def account_status(request:Request):
    _,n=session(request)
    with db() as c: return {"account_freeze":freeze_status(c,n)}

PREMIUM_PLANS={1:1499,12:899,24:499}

def premium_boundary(start,months):
    d=datetime.fromtimestamp(start,timezone.utc)
    index=d.year*12+d.month-1+months
    year,month=divmod(index,12)
    return int(d.replace(year=year,month=month+1,day=min(d.day,calendar.monthrange(year,month+1)[1])).timestamp())

def premium_renew(c,now):
    rows=c.execute("SELECT * FROM premium_subscriptions WHERE renew=1 AND paid_until<=?",(now,)).fetchall()
    for row in rows:
        n=row["number"]
        # No retroactive charges after outages, cancellation or insufficient funds.
        if row["paid_months"]>=row["months"] or premium_boundary(row["started"],row["paid_months"]+1)<=now or c.execute("SELECT 1 FROM account_freezes WHERE number=?",(n,)).fetchone():
            c.execute("UPDATE premium_subscriptions SET renew=0 WHERE number=?",(n,))
            continue
        if not c.execute("UPDATE wallets SET balance=balance-? WHERE number=? AND balance>=?",(row["price"],n,row["price"])).rowcount:
            c.execute("UPDATE premium_subscriptions SET renew=0 WHERE number=?",(n,))
            continue
        paid=row["paid_months"]+1
        c.execute("UPDATE premium_subscriptions SET paid_months=?,paid_until=?,renew=? WHERE number=?",(paid,premium_boundary(row["started"],paid),int(paid<row["months"]),n))

def premium_worker(stop):
    while not stop.is_set():
        try:
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                premium_renew(c,int(time.time()))
                c.commit()
        except Exception:
            print("Premium billing check failed",flush=True)
        stop.wait(60)

def premium_status(c,n):
    row=c.execute("SELECT * FROM premium_subscriptions WHERE number=?",(n,)).fetchone()
    wallet=c.execute("SELECT balance FROM wallets WHERE number=?",(n,)).fetchone()
    result=dict(row) if row else {}
    result.pop("number",None)
    result["active"]=bool(row and row["paid_until"]>int(time.time()))
    result["balance"]=wallet["balance"] if wallet else 1000
    result["limits"]={"bio":320 if result["active"] else 160,"caption":2048 if result["active"] else 1024,"storage_mb":1000 if result["active"] else 500,"attachment_mb":48 if result["active"] else 24}
    return result

class PremiumColor(BaseModel):
    color:int=Field(ge=-1,le=6)
    for_profile:bool=False

@app.put("/v1/premium/color")
def premium_color(body:PremiumColor,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        if body.color!=-1 and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
        c.execute("INSERT OR IGNORE INTO premium_colors(number) VALUES (?)",(n,))
        if body.for_profile:c.execute("UPDATE premium_colors SET profile_color=? WHERE number=?",(body.color,n))
        else:c.execute("UPDATE premium_colors SET name_color=? WHERE number=?",(body.color,n))
        c.commit()
    return public_profile(n,own=True)

class PremiumPurchase(BaseModel):
    months:int
    request_id:str=Field(min_length=16,max_length=80)

@app.get("/v1/premium")
def get_premium(request:Request):
    _,n=session(request)
    with db() as c:
        return premium_status(c,n)

@app.post("/v1/premium")
def buy_premium(body:PremiumPurchase,request:Request):
    _,n=session(request)
    price=PREMIUM_PLANS.get(body.months)
    if price is None: raise HTTPException(400,"Invalid plan")
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        prior=c.execute("SELECT months FROM premium_orders WHERE number=? AND request_id=?",(n,body.request_id)).fetchone()
        if prior:
            if prior["months"]!=body.months: raise HTTPException(409,"Order mismatch")
            return premium_status(c,n)
        if premium_status(c,n)["active"]: raise HTTPException(409,"Premium already active")
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(n,))
        if not c.execute("UPDATE wallets SET balance=balance-? WHERE number=? AND balance>=?",(price,n,price)).rowcount:
            raise HTTPException(409,"Insufficient stars")
        c.execute("INSERT OR REPLACE INTO premium_subscriptions VALUES (?,?,?,?,?,?,?)",(n,body.months,price,now,1,premium_boundary(now,1),int(body.months>1)))
        c.execute("INSERT INTO premium_orders VALUES (?,?,?)",(n,body.request_id,body.months))
        c.commit()
        return premium_status(c,n)

@app.post("/v1/premium/cancel")
def cancel_premium(request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("UPDATE premium_subscriptions SET renew=0 WHERE number=?",(n,))
        return premium_status(c,n)

@app.post("/v1/auth/logout")
def logout(request:Request):
    key,_=session(request)
    with db() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?",(key,))
    return {"ok":True}

class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1,max_length=64)
    username: str | None = Field(default=None,max_length=32)
    bio: str | None = Field(default=None,max_length=320)

class MessageCreate(BaseModel):
    recipient: str = Field(max_length=40)
    text: str = Field(min_length=1,max_length=4000)

def normalize_number(value):
    value=value.strip()
    if re.fullmatch(r"TG-[0-9]{4}-[0-9]{4}",value.upper()):
        return value.upper()
    with db() as c:
        if value.startswith("@") and re.fullmatch(r"@[A-Za-z0-9_]{5,32}",value):
            row=c.execute("SELECT number FROM profile_details WHERE username=? COLLATE NOCASE",(value[1:],)).fetchone()
        else:
            compact=re.sub(r"[\s()-]","",value)
            if not re.fullmatch(r"\+(?:7|1|388|888)000[0-9]{7}",compact):
                raise HTTPException(400,"Invalid Toxicgram number")
            row=c.execute("SELECT number FROM phone_aliases WHERE phone=?",(compact,)).fetchone()
    if not row: raise HTTPException(404,"Account not found")
    return row["number"]

def require_peer(c, number):
    if not c.execute("SELECT 1 FROM accounts WHERE number=? UNION SELECT 1 FROM bots WHERE number=? AND active=1",(number,number)).fetchone():
        raise HTTPException(404,"Account not found")

@app.get("/v1/profile")
def profile(request:Request):
    _,n=session(request)
    return public_profile(n)

@app.put("/v1/profile")
def update_profile(body:ProfileUpdate,request:Request):
    _,n=session(request)
    name=body.name.strip()
    if not name:
        raise HTTPException(400,"Empty name")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT INTO profiles VALUES (?,?) ON CONFLICT(number) DO UPDATE SET name=excluded.name",(n,name))
        c.execute("INSERT INTO profile_names VALUES (?,?,?) ON CONFLICT(number) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name",(n,name,""))
        c.execute("INSERT OR IGNORE INTO profile_details(number) VALUES (?)",(n,))
        if body.username is not None:
            username=body.username.strip().lstrip("@").lower()
            if username and not re.fullmatch(r"[a-z0-9_]{5,32}",username):
                raise HTTPException(400,"Invalid username")
            try:
                c.execute("UPDATE profile_details SET username=? WHERE number=?",(username or None,n))
            except sqlite3.IntegrityError:
                raise HTTPException(409,"Username taken")
        if body.bio is not None:
            if len(body.bio.strip())>160 and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
            c.execute("UPDATE profile_details SET bio=? WHERE number=?",(body.bio.strip(),n))
        c.commit()
    return public_profile(n)

class ProfilePatch(BaseModel):
    first_name:str|None=Field(default=None,max_length=64)
    last_name:str|None=Field(default=None,max_length=64)
    username:str|None=Field(default=None,max_length=32)
    bio:str|None=Field(default=None,max_length=320)

@app.put("/v1/profile/partial")
@app.patch("/v1/profile")
def patch_profile(body:ProfilePatch,request:Request):
    _,n=session(request)
    if body.username is not None and body.username and not re.fullmatch(r"[a-zA-Z0-9_]{5,32}",body.username): raise HTTPException(400,"Invalid username")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if body.first_name is not None or body.last_name is not None:
            old=c.execute("SELECT first_name,last_name FROM profile_names WHERE number=?",(n,)).fetchone()
            p=c.execute("SELECT name FROM profiles WHERE number=?",(n,)).fetchone()
            first=body.first_name.strip() if body.first_name is not None else old["first_name"] if old else p["name"] if p else n
            last=body.last_name.strip() if body.last_name is not None else old["last_name"] if old else ""
            if not first: raise HTTPException(400,"Empty name")
            c.execute("INSERT INTO profile_names VALUES (?,?,?) ON CONFLICT(number) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name",(n,first,last))
            c.execute("INSERT INTO profiles VALUES (?,?) ON CONFLICT(number) DO UPDATE SET name=excluded.name",(n,(first+" "+last).strip()))
        c.execute("INSERT OR IGNORE INTO profile_details(number) VALUES (?)",(n,))
        if body.username is not None:
            try:c.execute("UPDATE profile_details SET username=? WHERE number=?",(body.username.lower() or None,n))
            except sqlite3.IntegrityError:raise HTTPException(409,"Username taken")
        if body.bio is not None:
            if len(body.bio.strip())>160 and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
            c.execute("UPDATE profile_details SET bio=? WHERE number=?",(body.bio.strip(),n))
        c.commit()
    return public_profile(n)

@app.get("/v1/username/check")
def check_username(request:Request,username:str):
    _,n=session(request)
    if not re.fullmatch(r"[a-zA-Z0-9_]{5,32}",username):raise HTTPException(400,"Invalid username")
    with db() as c:
        occupied=c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE AND number<>?",(username,n)).fetchone()
    return {"available":not bool(occupied)}

@app.get("/v1/users-search")
def users_search(request:Request,q:str):
    _,n=session(request)
    q=q.strip().lstrip("@")[:64].lower()
    if len(q)<2:return {"users":[]}
    if not allow("lookup:"+n):raise HTTPException(429,"Too many requests")
    with db() as c:
        rows=c.execute("""SELECT a.number FROM (SELECT number FROM accounts UNION SELECT number FROM bots WHERE active=1) a LEFT JOIN profiles p ON p.number=a.number LEFT JOIN profile_details d ON d.number=a.number LEFT JOIN phone_aliases ph ON ph.number=a.number WHERE a.number<>? AND (instr(lower(COALESCE(p.name,'')),?)>0 OR instr(lower(COALESCE(d.username,'')),?)>0 OR instr(COALESCE(ph.phone,''),?)>0) AND NOT EXISTS(SELECT 1 FROM blocks b WHERE (b.owner=? AND b.peer=a.number) OR (b.owner=a.number AND b.peer=?)) LIMIT 20""",(n,q,q,q,n,n)).fetchall()
    return {"users":[public_profile(x["number"]) for x in rows]}

@app.get("/v1/users/{number}")
def lookup(number:str,request:Request):
    _,n=session(request)
    if not allow("profile-read:"+n,180):
        raise HTTPException(429,"Too many requests")
    peer=normalize_number(number)
    with db() as c:
        require_peer(c,peer)
        pass
    p=public_profile(peer,own=peer==n)
    with db() as c:p.update(visible_presence(c,n,peer))
    return p

@app.get("/v1/chats")
def chats(request:Request):
    _,n=session(request)
    with db() as c:
        rows=c.execute("""
        WITH relevant AS (
          SELECT *, CASE WHEN sender=? THEN recipient ELSE sender END AS peer
          FROM messages WHERE (sender=? OR recipient=?) AND NOT EXISTS (SELECT 1 FROM hidden_messages h WHERE h.owner=? AND h.message_id=messages.id)
        ), latest AS (SELECT peer,MAX(id) AS id FROM relevant GROUP BY peer)
        SELECT r.peer AS number,COALESCE(p.name,r.peer) AS name,r.body AS text,r.created,r.id, COALESCE(s.pinned,0) AS pinned, COALESCE(s.archived,0) AS archived, (SELECT COUNT(*) FROM relevant v WHERE v.peer=r.peer AND v.sender=r.peer AND v.sender<>? AND v.id>COALESCE(rs.last_id,0)) AS unread
        FROM latest l JOIN relevant r ON r.id=l.id LEFT JOIN profiles p ON p.number=r.peer
        LEFT JOIN chat_settings s ON s.owner=? AND s.peer=r.peer LEFT JOIN read_state rs ON rs.owner=? AND rs.peer=r.peer
        ORDER BY pinned DESC,r.id DESC LIMIT 100
        """,(n,n,n,n,n,n,n)).fetchall()
    result=[]
    for row in rows:
        item=dict(row)
        p=public_profile(item["number"])
        item["phone"]=p["phone"]
        item["avatar"]=p["avatar"]
        item["first_name"]=p["first_name"]
        item["last_name"]=p["last_name"]
        item["username"]=p["username"]
        item["premium"]=p["premium"]
        item["verification"]=p["verification"]
        with db() as c:
            seen=visible_presence(c,n,item["number"])
        item.update(seen)
        if item["name"]==item["number"]: item["name"]=item["phone"]
        result.append(item)
    return {"chats":result}

def visible_presence(c,viewer,peer):
    # Exact presence is shared only with existing conversation partners, never blocked accounts.
    if viewer!=peer and (not c.execute("SELECT 1 FROM messages WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?) LIMIT 1",(viewer,peer,peer,viewer)).fetchone() or c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(viewer,peer,peer,viewer)).fetchone()):
        return {"last_seen":0,"online_until":0}
    row=c.execute("SELECT last_seen FROM presence WHERE number=? AND NOT EXISTS(SELECT 1 FROM account_freezes WHERE number=?)",(peer,peer)).fetchone()
    seen=row["last_seen"] if row else 0
    return {"last_seen":seen,"online_until":seen+25 if seen else 0}

# Free daily activity rewards: no purchase, no random stake, server clock only.
REWARD_STEP=600
REWARD_STARS=250
REWARD_DAILY_CAP=1800

def record_reward_activity(c,n,now):
    day=now//86400
    row=c.execute("SELECT seconds,last_seen FROM activity_reward_days WHERE number=? AND day=?",(n,day)).fetchone()
    # Existing foreground sync ticks count at most the elapsed interval; long
    # gaps, duplicate devices and repeated requests cannot accelerate the clock.
    delta=now-row["last_seen"] if row else 0
    elapsed=delta if 0<delta<=20 else 0
    if row:
        c.execute("UPDATE activity_reward_days SET seconds=MIN(?,seconds+?),last_seen=MAX(last_seen,?) WHERE number=? AND day=?",(REWARD_DAILY_CAP,elapsed,now,n,day))
    else:
        c.execute("INSERT INTO activity_reward_days(number,day,last_seen) VALUES (?,?,?)",(n,day,now))

def reward_state(c,n,now):
    row=c.execute("SELECT seconds,claimed FROM activity_reward_days WHERE number=? AND day=?",(n,now//86400)).fetchone()
    seconds=row["seconds"] if row else 0
    claimed=row["claimed"] if row else 0
    return {"enabled":bool(c.execute("SELECT 1 FROM activity_reward_optin WHERE number=?",(n,)).fetchone()),"seconds":seconds,"claimed":claimed,"available":max(0,seconds//REWARD_STEP-claimed)*REWARD_STARS,"step_seconds":REWARD_STEP,"step_stars":REWARD_STARS,"daily_cap_seconds":REWARD_DAILY_CAP,"resets_at":(now//86400+1)*86400}

@app.get("/v1/rewards")
def get_rewards(request:Request):
    _,n=session(request)
    with db() as c:return reward_state(c,n,int(time.time()))

class RewardOptIn(BaseModel):
    enabled:bool

@app.put("/v1/rewards")
def reward_optin(body:RewardOptIn,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        if body.enabled:c.execute("INSERT OR IGNORE INTO activity_reward_optin VALUES (?)",(n,))
        else:c.execute("DELETE FROM activity_reward_optin WHERE number=?",(n,))
        c.execute("UPDATE activity_reward_days SET last_seen=0 WHERE number=? AND day=?",(n,int(time.time())//86400))
        c.commit()
        return reward_state(c,n,int(time.time()))

@app.post("/v1/rewards/claim")
def claim_rewards(request:Request):
    _,n=session(request)
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        data=reward_state(c,n,now)
        if data["available"]:
            money_change(c,n,0,data["available"],"activity.reward")
            c.execute("UPDATE activity_reward_days SET claimed=seconds/? WHERE number=? AND day=?",(REWARD_STEP,n,now//86400))
        c.commit()
        return dict(reward_state(c,n,now),credited=data["available"])

@app.get("/v1/sync")
def sync_messages(request:Request,after:int=0,ghost:bool=False,deleted_after:int=0,reaction_after:int=0):
    _,n=session(request)
    if after<0:raise HTTPException(400,"Invalid cursor")
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM activity_reward_optin WHERE number=?",(n,)).fetchone() and not c.execute("SELECT 1 FROM account_freezes WHERE number=?",(n,)).fetchone():
            record_reward_activity(c,n,now)
        if ghost:
            c.execute("UPDATE presence SET last_seen=MIN(last_seen,?) WHERE number=?",(now-26,n))
        else:
            c.execute("INSERT INTO presence VALUES (?,?) ON CONFLICT(number) DO UPDATE SET last_seen=excluded.last_seen",(n,now))
        rows=c.execute("""SELECT m.id,m.sender,m.recipient,m.body AS text,m.created,COALESCE(e.edited,0) AS edited
          FROM messages m LEFT JOIN message_edits e ON e.message_id=m.id
          WHERE ((m.recipient=? AND m.sender<>?) OR (m.sender=? AND EXISTS(SELECT 1 FROM gift_transfers tr WHERE tr.message_id=m.id))) AND m.id>?
          AND NOT EXISTS(SELECT 1 FROM hidden_messages h WHERE h.owner=? AND h.message_id=m.id)
          AND (?<>0 OR m.sender=? OR m.id>COALESCE((SELECT rs.last_id FROM read_state rs WHERE rs.owner=? AND rs.peer=m.sender),0))
          ORDER BY m.id LIMIT 101""",(n,n,n,after,n,after,n,n)).fetchall()
        batch=rows[:100]
        cursor=batch[-1]["id"] if batch else max(after,c.execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE recipient=? OR (sender=? AND EXISTS(SELECT 1 FROM gift_transfers tr WHERE tr.message_id=messages.id))",(n,n)).fetchone()[0])
        peers=c.execute("""SELECT peer,MAX(id) AS latest FROM (
          SELECT sender AS peer,id FROM messages WHERE recipient=? AND sender<>?
          UNION ALL SELECT recipient AS peer,id FROM messages WHERE sender=? AND recipient<>?)
          GROUP BY peer ORDER BY latest DESC LIMIT 100""",(n,n,n,n)).fetchall()
        numbers=set(x["peer"] for x in peers)|{x["recipient"] if x["sender"]==n else x["sender"] for x in batch}
        statuses=[]
        for peer in numbers:
            st=visible_presence(c,n,peer)
            read=c.execute("SELECT last_id FROM read_state WHERE owner=? AND peer=?",(peer,n)).fetchone()
            inbox=c.execute("SELECT last_id FROM read_state WHERE owner=? AND peer=?",(n,peer)).fetchone()
            statuses.append({"number":peer,**st,"read_outbox":read["last_id"] if read else 0,"read_inbox":inbox["last_id"] if inbox else 0})
        c.commit()
    delivered=[]
    with db() as c:
        for row in batch:
            item=dict(row)
            attachment=c.execute("SELECT m.id,m.name,m.mime,m.size,COALESCE(d.kind,'file') AS kind,COALESCE(d.duration,0) AS duration,COALESCE(d.width,0) AS width,COALESCE(d.height,0) AS height FROM media m JOIN message_media a ON a.media_id=m.id LEFT JOIN attachment_details d ON d.media_id=m.id WHERE a.message_id=?",(item["id"],)).fetchone()
            item["attachment"]=dict(attachment) if attachment else None
            item["gift"]=gift_receipt(c,item["id"])
            item["gift_transfer"]=gift_transfer_notice(c,item["id"],n)
            if item["gift_transfer"]:item["text"]=item["gift_transfer"]["text"]
            delivered.append(item)
    profiles=[]
    for peer in {x["recipient"] if x["sender"]==n else x["sender"] for x in batch}:
        p=public_profile(peer)
        st=next((x for x in statuses if x["number"]==peer),{})
        p.update(st);profiles.append(p)
    with db() as c:
        freeze=freeze_status(c,n)
        launcher=c.execute("SELECT default_icon FROM launcher_config WHERE id=1").fetchone()[0]
        active_premium=premium_status(c,n)["active"]
        changes=c.execute("""SELECT rc.id,rc.message_id,m.sender,m.recipient FROM reaction_changes rc JOIN messages m ON m.id=rc.message_id WHERE rc.id>? AND (m.sender=? OR m.recipient=?) AND NOT EXISTS(SELECT 1 FROM hidden_messages h WHERE h.owner=? AND h.message_id=m.id) ORDER BY rc.id LIMIT 101""",(max(0,reaction_after),n,n,n)).fetchall()
        reaction_events=[dict(x,reactions=reaction_state(c,x["message_id"],n)) for x in changes[:100]]
        reaction_cursor=changes[min(99,len(changes)-1)]["id"] if changes else max(0,reaction_after)
        deleted=c.execute("SELECT id,message_id,sender FROM message_tombstones WHERE recipient=? AND id>? AND deleted>? ORDER BY id LIMIT 101",(n,max(0,deleted_after),now-2592000)).fetchall()
    deletion_cursor=deleted[min(99,len(deleted)-1)]["id"] if deleted else max(0,deleted_after)
    return {"reaction_events":reaction_events,"reaction_cursor":reaction_cursor,"deleted_messages":[dict(x) for x in deleted[:100]],"deleted_cursor":deletion_cursor,"messages":delivered,"users":profiles,"statuses":statuses,"cursor":cursor,"more":len(rows)>100 or len(deleted)>100 or len(changes)>100,"server_time":now,"account_freeze":freeze,"launcher_icon_default":launcher,"premium_active":active_premium}

@app.get("/v1/chats/{number}/messages")
def history(number:str,request:Request,after:int=0,before:int=0):
    _,n=session(request)
    peer=normalize_number(number)
    if after<0 or before<0 or (after and before):
        raise HTTPException(400,"Invalid cursor")
    with db() as c:
        require_peer(c,peer)
        base="SELECT id,sender,recipient,body AS text,created,COALESCE((SELECT edited FROM message_edits e WHERE e.message_id=messages.id),0) AS edited FROM messages WHERE ((sender=? AND recipient=?) OR (sender=? AND recipient=?)) AND NOT EXISTS (SELECT 1 FROM hidden_messages h WHERE h.owner=? AND h.message_id=messages.id)"
        args=(n,peer,peer,n,n)
        if after:
            rows=c.execute(base+" AND id>? ORDER BY id ASC LIMIT 100",args+(after,)).fetchall()
        elif before:
            rows=list(reversed(c.execute(base+" AND id<? ORDER BY id DESC LIMIT 100",args+(before,)).fetchall()))
        else:
            rows=list(reversed(c.execute(base+" ORDER BY id DESC LIMIT 100",args).fetchall()))
        result=[]
        for row in rows:
            item=dict(row)
            attachment=c.execute("SELECT m.id,m.name,m.mime,m.size,COALESCE(d.kind,'file') AS kind,COALESCE(d.duration,0) AS duration,COALESCE(d.width,0) AS width,COALESCE(d.height,0) AS height FROM media m JOIN message_media a ON a.media_id=m.id LEFT JOIN attachment_details d ON d.media_id=m.id WHERE a.message_id=?",(item["id"],)).fetchone()
            item["attachment"]=dict(attachment) if attachment else None
            item["gift"]=gift_receipt(c,item["id"])
            item["gift_transfer"]=gift_transfer_notice(c,item["id"],n)
            if item["gift_transfer"]:item["text"]=item["gift_transfer"]["text"]
            item["reactions"]=reaction_state(c,item["id"],n)
            item["read"]=bool(c.execute("SELECT 1 FROM read_state WHERE owner=? AND peer=? AND last_id>=?",(item["recipient"],item["sender"],item["id"])).fetchone()) or item["recipient"]==item["sender"]
            result.append(item)
    return {"messages":result}

@app.post("/v1/messages")
def send(body:MessageCreate,request:Request):
    _,n=session(request)
    if not allow("send:"+n):
        raise HTTPException(429,"Too many messages")
    peer=normalize_number(body.recipient)
    value=body.text.strip()
    if not value:
        raise HTTPException(400,"Empty message")
    now=int(time.time())
    with db() as c:
        require_peer(c,peer)
        if c.execute("SELECT 1 FROM account_notice_sender WHERE number=?",(peer,)).fetchone(): raise HTTPException(403,"READ_ONLY_SERVICE_CHAT")
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone():
            raise HTTPException(403,"Messaging unavailable")
        cur=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(n,peer,value,now))
        mid=cur.lastrowid
        manager=c.execute("SELECT 1 FROM bot_manager WHERE number=?",(peer,)).fetchone()
    if manager:
        manager_reply(n,peer,value)
    return {"id":mid,"sender":n,"recipient":peer,"text":value,"created":now}

class EditMessage(BaseModel):
    text: str = Field(min_length=1,max_length=4000)

class ChatSettings(BaseModel):
    pinned: bool | None = None
    archived: bool | None = None

class MarkRead(BaseModel):
    last_id: int = Field(ge=0)

def own_message(c, n, mid):
    row=c.execute("SELECT * FROM messages WHERE id=? AND (sender=? OR recipient=?)",(mid,n,n)).fetchone()
    if not row:
        raise HTTPException(404,"Message not found")
    return row

@app.put("/v1/messages/{mid}")
def edit_message(mid:int, body:EditMessage, request:Request):
    _,n=session(request)
    value=body.text.strip()
    if not value: raise HTTPException(400,"Empty message")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=own_message(c,n,mid)
        if row["sender"]!=n: raise HTTPException(403,"Only sender can edit")
        if c.execute("SELECT 1 FROM gift_transfers WHERE message_id=?",(mid,)).fetchone():raise HTTPException(400,"Cannot edit gift transfer receipt")
        if c.execute("SELECT 1 FROM message_media WHERE message_id=?",(mid,)).fetchone(): raise HTTPException(400,"Cannot edit an attachment")
        c.execute("UPDATE messages SET body=? WHERE id=?",(value,mid))
        c.execute("INSERT INTO message_edits VALUES (?,?) ON CONFLICT(message_id) DO UPDATE SET edited=excluded.edited",(mid,int(time.time())))
        c.commit()
    return {"ok":True}

@app.delete("/v1/messages/{mid}")
def delete_message(mid:int,request:Request,everyone:bool=False):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=own_message(c,n,mid)
        if everyone:
            if row["sender"]!=n: raise HTTPException(403,"Only sender can delete for everyone")
            if c.execute("SELECT 1 FROM gift_transfers WHERE message_id=?",(mid,)).fetchone():raise HTTPException(400,"Cannot delete gift transfer receipt for everyone")
            c.execute("INSERT INTO message_tombstones(message_id,sender,recipient,deleted) VALUES (?,?,?,?)",(mid,row["sender"],row["recipient"],int(time.time())))
            c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM message_media WHERE message_id=?)",(mid,))
            c.execute("DELETE FROM message_media WHERE message_id=?",(mid,))
            c.execute("DELETE FROM messages WHERE id=?",(mid,))
            c.execute("DELETE FROM hidden_messages WHERE message_id=?",(mid,))
            c.execute("DELETE FROM message_edits WHERE message_id=?",(mid,))
            c.execute("DELETE FROM reactions WHERE message_id=?",(mid,))
        else:
            c.execute("INSERT OR IGNORE INTO hidden_messages VALUES (?,?)",(n,mid))
        c.commit()
    return {"ok":True}

@app.put("/v1/chats/{number}/settings")
def chat_settings(number:str, body:ChatSettings,request:Request):
    _,n=session(request)
    peer=normalize_number(number)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,peer)
        c.execute("INSERT OR IGNORE INTO chat_settings(owner,peer) VALUES (?,?)",(n,peer))
        if body.pinned is not None: c.execute("UPDATE chat_settings SET pinned=? WHERE owner=? AND peer=?",(int(body.pinned),n,peer))
        if body.archived is not None: c.execute("UPDATE chat_settings SET archived=? WHERE owner=? AND peer=?",(int(body.archived),n,peer))
        c.commit()
    return {"ok":True}

@app.put("/v1/chats/{number}/read")
def mark_read(number:str,body:MarkRead,request:Request):
    _,n=session(request)
    peer=normalize_number(number)
    with db() as c:
        require_peer(c,peer)
        last=c.execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE sender=? AND recipient=? AND id<=?",(peer,n,body.last_id)).fetchone()[0]
        c.execute("INSERT INTO read_state VALUES (?,?,?) ON CONFLICT(owner,peer) DO UPDATE SET last_id=MAX(last_id,excluded.last_id)",(n,peer,last))
    return {"ok":True}

def reaction_state(c,mid,viewer):
    return [dict(x) for x in c.execute("SELECT emoji,COUNT(*) AS count,MAX(owner=?) AS chosen FROM reactions WHERE message_id=? GROUP BY emoji",(viewer,mid))]

class Reaction(BaseModel):
    emoji: str = Field(max_length=16)

@app.put("/v1/messages/{mid}/reaction")
def react(mid:int, body:Reaction, request:Request):
    _,n=session(request)
    normal=("","👍","❤️","🔥","😂","😢","👎")
    extra=("🥰","🤩","😍","👏","🎉","💯","⚡","🦄","💎","😎","🤯","🫡","🥳","💔","😱","🤔","🙈","👀","🤝","🏆")
    if body.emoji not in normal+extra:raise HTTPException(400,"Unsupported reaction")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        message=own_message(c,n,mid)
        peer=message["recipient"] if message["sender"]==n else message["sender"]
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone():raise HTTPException(403,"Messaging unavailable")
        if body.emoji in extra and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
        if body.emoji:
            c.execute("INSERT INTO reactions VALUES (?,?,?) ON CONFLICT(message_id,owner) DO UPDATE SET emoji=excluded.emoji",(mid,n,body.emoji))
        else:
            c.execute("DELETE FROM reactions WHERE message_id=? AND owner=?",(mid,n))
        c.execute("DELETE FROM reaction_changes WHERE message_id=?",(mid,))
        c.execute("INSERT INTO reaction_changes(message_id) VALUES (?)",(mid,))
        result=reaction_state(c,mid,n)
        c.commit()
    return {"ok":True,"reactions":result}

class BlockUpdate(BaseModel):
    blocked: bool

@app.put("/v1/users/{number}/block")
def block(number:str,body:BlockUpdate,request:Request):
    _,n=session(request)
    peer=normalize_number(number)
    if peer==n: raise HTTPException(400,"Cannot block yourself")
    with db() as c:
        require_peer(c,peer)
        if body.blocked: c.execute("INSERT OR IGNORE INTO blocks VALUES (?,?)",(n,peer))
        else: c.execute("DELETE FROM blocks WHERE owner=? AND peer=?",(n,peer))
    return {"ok":True}

class RoomCreate(BaseModel):
    title: str = Field(min_length=1,max_length=80)
    kind: str = Field(max_length=10)
    about:str=Field(default="",max_length=255)
    mode:str=Field(default="basic",pattern=r"^(basic|channel)$")
    members:list[str]=Field(default_factory=list,max_length=100)

class RoomInvite(BaseModel):
    number: str = Field(max_length=40)

class RoomText(BaseModel):
    text: str = Field(min_length=1,max_length=4000)

def ensure_community_membership(c, n):
    for rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
        if not c.execute("SELECT 1 FROM room_members WHERE room_id=? AND number=?",(rid,n)).fetchone():
            c.execute("""INSERT OR IGNORE INTO room_members(room_id,number)
                SELECT ?,? WHERE EXISTS(SELECT 1 FROM rooms WHERE id=?)
                AND EXISTS(SELECT 1 FROM registrations WHERE number=? UNION SELECT 1 FROM accounts WHERE number=?)""",(rid,n,rid,n,n))

def get_room(c, rid, n):
    if rid in (COMMUNITY_ROOM,OFFICIAL_ROOM):
        ensure_community_membership(c,n)
    row=c.execute("SELECT r.* FROM rooms r JOIN room_members m ON m.room_id=r.id WHERE r.id=? AND m.number=?",(rid,n)).fetchone()
    if not row: raise HTTPException(404,"Room not found")
    return row

@app.post("/v1/rooms")
def create_room(body:RoomCreate,request:Request):
    _,n=session(request)
    if not allow("room_create:"+n): raise HTTPException(429,"Too many requests")
    title=body.title.strip()
    if not title or body.kind not in ("group","channel"): raise HTTPException(400,"Invalid room")
    rid=secrets.token_hex(12)
    members=set(normalize_number(x) for x in body.members)
    members.discard(n)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        for peer in members:
            require_peer(c,peer)
            if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone():raise HTTPException(403,"Invitation unavailable")
        c.execute("INSERT INTO rooms VALUES (?,?,?,?)",(rid,n,title,body.kind))
        numeric=c.execute("INSERT INTO room_meta(room_id,about,mode,created) VALUES (?,?,?,?)",(rid,body.about,"channel" if body.kind=="channel" else body.mode,int(time.time()))).lastrowid
        c.execute("INSERT INTO room_members VALUES (?,?)",(rid,n))
        for peer in members:c.execute("INSERT INTO room_members VALUES (?,?)",(rid,peer))
        c.commit()
    return {"id":rid,"numeric_id":numeric,"title":title,"kind":body.kind,"owner":n,"mode":"channel" if body.kind=="channel" else body.mode,"about":body.about,"created":int(time.time()),"members":len(members)+1}

@app.get("/v1/rooms")
def list_rooms(request:Request):
    _,n=session(request)
    with db() as c:
        ensure_community_membership(c,n)
        rows=c.execute("SELECT r.*, meta.numeric_id,meta.mode,meta.about,meta.created, (SELECT COUNT(*) FROM room_members x WHERE x.room_id=r.id) AS members FROM rooms r JOIN room_meta meta ON meta.room_id=r.id JOIN room_members m ON r.id=m.room_id WHERE m.number=? ORDER BY (r.id IN (?,?)) DESC,r.title COLLATE NOCASE LIMIT 100",(n,COMMUNITY_ROOM,OFFICIAL_ROOM)).fetchall()
    return {"rooms":[dict(row,system_community=row["id"]==COMMUNITY_ROOM,can_leave=row["id"] not in (COMMUNITY_ROOM,OFFICIAL_ROOM) and row["owner"]!=n) for row in rows]}

@app.get("/v1/rooms/sync")
def sync_rooms(request:Request,after:int=0):
    _,n=session(request)
    if after<0: raise HTTPException(400,"Invalid cursor")
    with db() as c:
        ensure_community_membership(c,n)
        rows=c.execute("""SELECT m.id,m.sender,m.body AS text,m.created,m.room_id
            FROM room_messages m JOIN room_members member ON member.room_id=m.room_id
            WHERE member.number=? AND m.id>? ORDER BY m.id LIMIT 101""",(n,after)).fetchall()
        batch=rows[:100]
        rooms=c.execute("""SELECT r.*,meta.numeric_id,meta.mode,meta.about,meta.created,
            (SELECT COUNT(*) FROM room_members x WHERE x.room_id=r.id) AS members
            FROM rooms r JOIN room_meta meta ON meta.room_id=r.id
            JOIN room_members member ON member.room_id=r.id WHERE member.number=?""",(n,)).fetchall()
        cursor=batch[-1]["id"] if batch else after
    with db() as c:
        delivered=[room_media_item(c,x) for x in batch]
    return {"messages":delivered,"rooms":[dict(x,system_community=x["id"]==COMMUNITY_ROOM,can_leave=x["id"] not in (COMMUNITY_ROOM,OFFICIAL_ROOM) and x["owner"]!=n) for x in rooms],
            "users":[public_profile(peer,own=peer==n) for peer in {x["sender"] for x in batch}],
            "cursor":cursor,"more":len(rows)>100}

@app.get("/v1/rooms/by-id/{numeric}")
def room_by_id(numeric:int,request:Request,offset:int=0,limit:int=0,member_filter:str="recent",q:str=""):
    _,n=session(request)
    if offset<0 or limit<0 or limit>1000 or len(q)>100 or member_filter not in ("recent","search","admins","bots","contacts","empty"): raise HTTPException(400,"Invalid member page")
    with db() as c:
        ensure_community_membership(c,n)
        row=c.execute("SELECT r.*,meta.numeric_id,meta.mode,meta.about,meta.created,(SELECT COUNT(*) FROM room_members x WHERE x.room_id=r.id) AS members FROM rooms r JOIN room_meta meta ON meta.room_id=r.id JOIN room_members m ON m.room_id=r.id WHERE meta.numeric_id=? AND m.number=?",(numeric,n)).fetchone()
        if not row:raise HTTPException(404,"Room not found")
        # Legacy Android clients do not request pages; return the complete
        # community roster by default. Other rooms keep their old page size.
        page_size=limit or (-1 if row["id"] in (COMMUNITY_ROOM,OFFICIAL_ROOM) else 100)
        query="""FROM room_members m LEFT JOIN profiles p ON p.number=m.number LEFT JOIN profile_details d ON d.number=m.number
            LEFT JOIN phone_aliases a ON a.number=m.number WHERE m.room_id=?"""
        args=[row["id"]]
        if member_filter=="admins":query+=" AND m.number=?";args.append(row["owner"])
        if member_filter=="bots":query+=" AND EXISTS(SELECT 1 FROM bots b WHERE b.number=m.number AND b.active=1)"
        if member_filter=="contacts":query+=" AND EXISTS(SELECT 1 FROM messages z WHERE (z.sender=? AND z.recipient=m.number) OR (z.recipient=? AND z.sender=m.number))";args.extend((n,n))
        if member_filter=="empty":query+=" AND 0"
        if q:
            query+=" AND (instr(lower(COALESCE(p.name,'')),lower(?))>0 OR instr(lower(COALESCE(d.username,'')),lower(?))>0 OR instr(COALESCE(a.phone,''),?)>0)"
            args.extend((q,q.lstrip("@"),q))
        count=c.execute("SELECT COUNT(*) "+query,args).fetchone()[0]
        members=c.execute("SELECT m.number "+query+" ORDER BY m.number LIMIT ? OFFSET ?",args+[page_size,offset]).fetchall()
    next_offset=offset+len(members)
    return {"room":dict(row,system_community=row["id"]==COMMUNITY_ROOM,can_leave=row["id"] not in (COMMUNITY_ROOM,OFFICIAL_ROOM) and row["owner"]!=n),"users":[public_profile(x["number"]) for x in members],"next_offset":next_offset if next_offset<count else None,"filtered_count":count}

class RoomPatch(BaseModel):
    title:str|None=Field(default=None,min_length=1,max_length=80)
    about:str|None=Field(default=None,max_length=255)

@app.put("/v1/rooms/{rid}")
def edit_room(rid:str,body:RoomPatch,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=get_room(c,rid,n)
        if row["owner"]!=n:raise HTTPException(403,"Only owner can edit")
        if body.title is not None:
            title=body.title.strip()
            if not title:raise HTTPException(400,"Empty title")
            c.execute("UPDATE rooms SET title=? WHERE id=?",(title,rid))
        if body.about is not None:c.execute("UPDATE room_meta SET about=? WHERE room_id=?",(body.about.strip(),rid))
        c.commit()
    return {"ok":True}

@app.delete("/v1/rooms/{rid}/members/{number}")
def remove_room_member(rid:str,number:str,request:Request):
    _,n=session(request)
    peer=normalize_number(number)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=get_room(c,rid,n)
        if rid in (COMMUNITY_ROOM,OFFICIAL_ROOM) or peer==row["owner"] or (row["owner"]!=n and peer!=n):
            raise HTTPException(403,"Membership protected")
        c.execute("DELETE FROM room_members WHERE room_id=? AND number=?",(rid,peer))
        c.commit()
    return {"ok":True}

@app.post("/v1/rooms/{rid}/invite")
def invite_room(rid:str,body:RoomInvite,request:Request):
    _,n=session(request)
    if not allow("invite:"+n): raise HTTPException(429,"Too many requests")
    peer=normalize_number(body.number)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=get_room(c,rid,n)
        if row["owner"]!=n: raise HTTPException(403,"Only owner can invite")
        require_peer(c,peer)
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone(): raise HTTPException(403,"Invitation unavailable")
        c.execute("INSERT OR IGNORE INTO room_members VALUES (?,?)",(rid,peer))
        c.commit()
    return {"ok":True}

@app.get("/v1/rooms/{rid}/messages")
def room_history(rid:str,request:Request,before:int=0):
    _,n=session(request)
    with db() as c:
        get_room(c,rid,n)
        rows=c.execute("SELECT m.id,m.sender,m.body AS text,m.created,COALESCE(p.name,m.sender) AS name FROM room_messages m LEFT JOIN profiles p ON p.number=m.sender WHERE m.room_id=? AND (?=0 OR m.id<?) ORDER BY m.id DESC LIMIT 100",(rid,before,before)).fetchall()
        delivered=[room_media_item(c,row) for row in reversed(rows)]
    return {"messages":delivered,"users":[public_profile(x,own=x==n) for x in {row["sender"] for row in rows}]}

@app.post("/v1/rooms/{rid}/messages")
def room_send(rid:str,body:RoomText,request:Request):
    _,n=session(request)
    if not allow("send:"+n): raise HTTPException(429,"Too many messages")
    value=body.text.strip()
    if not value: raise HTTPException(400,"Empty message")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=get_room(c,rid,n)
        if row["kind"]=="channel" and row["owner"]!=n: raise HTTPException(403,"Only owner can post")
        created=int(time.time())
        mid=c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(rid,n,value,created)).lastrowid
        c.commit()
    return {"id":mid,"created":created}

@app.delete("/v1/rooms/{rid}/membership")
def leave_room(rid:str,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=get_room(c,rid,n)
        if rid in (COMMUNITY_ROOM,OFFICIAL_ROOM): raise HTTPException(403,"SYSTEM_COMMUNITY_MEMBERSHIP_REQUIRED")
        if row["owner"]==n: raise HTTPException(400,"Owner cannot leave")
        c.execute("DELETE FROM room_members WHERE room_id=? AND number=?",(rid,n))
        c.commit()
    return {"ok":True}

MAX_MEDIA=50*1024*1024
MAX_AVATAR=512*1024
USER_STORAGE=500*1024*1024
TOTAL_STORAGE=5*1024*1024*1024

async def read_limited(request,limit):
    chunks=bytearray()
    async for chunk in request.stream():
        if len(chunks)+len(chunk)>limit:
            raise HTTPException(413,"File too large")
        chunks.extend(chunk)
    if not chunks: raise HTTPException(400,"Empty file")
    return bytes(chunks)

def file_mime(raw,declared):
    if raw.startswith(b"\xff\xd8\xff"): return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"): return "image/png"
    if len(raw)>12 and raw[:4]==b"RIFF" and raw[8:12]==b"WEBP": return "image/webp"
    if len(raw)>12 and raw[4:8]==b"ftyp": return "audio/mp4" if declared=="audio/mp4" else "video/mp4"
    if raw.startswith(b"OggS"): return "audio/ogg"
    if raw.startswith(b"%PDF-"): return "application/pdf"
    if raw.startswith(b"ID3"): return "audio/mpeg"
    return "application/octet-stream"

def store_media(c,n,name,mime,raw):
    own=c.execute("SELECT COALESCE(SUM(size),0) FROM media WHERE owner=?",(n,)).fetchone()[0]
    total=c.execute("SELECT COALESCE(SUM(size),0) FROM media").fetchone()[0]
    quota=USER_STORAGE*(2 if premium_status(c,n)["active"] else 1)
    if own+len(raw)>quota or total+len(raw)>TOTAL_STORAGE:
        raise HTTPException(507,"Storage quota exceeded")
    # Reserve room for SQLite WAL, account data and message writes.
    import shutil
    disk=shutil.disk_usage(Path(DB).parent)
    reserve=max(128*1024*1024, disk.total//10)
    if disk.free < reserve+3*len(raw):
        raise HTTPException(507,"Insufficient disk space")
    mid=secrets.token_hex(16)
    c.execute("INSERT INTO media VALUES (?,?,?,?,?,?)",(mid,n,name,mime,raw,len(raw)))
    return mid

def put_attachment(n,peer,name,declared,raw,kind="file",duration=0,width=0,height=0,request_id="",caption=""):
    signature=hashlib.sha256(raw).hexdigest()+":"+peer+":"+kind+":"+name+":"+str(duration)+":"+str(width)+":"+str(height)+":"+caption
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,peer)
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone(): raise HTTPException(403,"Messaging unavailable")
        if request_id:
            previous=c.execute("SELECT o.signature,m.id,m.created,a.media_id FROM attachment_orders o JOIN messages m ON m.id=o.message_id JOIN message_media a ON a.message_id=m.id WHERE o.sender=? AND o.request_id=?",(n,request_id)).fetchone()
            if previous:
                if previous["signature"]!=signature:raise HTTPException(409,"Upload request mismatch")
                return {"id":previous["id"],"attachment":previous["media_id"],"created":previous["created"]}
            if c.execute("SELECT 1 FROM attachment_orders WHERE sender=? AND request_id=?",(n,request_id)).fetchone():raise HTTPException(409,"Upload already used")
        if len(caption)>1024 and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
        if len(raw)>(48 if premium_status(c,n)["active"] else 24)*1024*1024:raise HTTPException(413,"File too large")
        mime=file_mime(raw,declared)
        if kind=="voice" and mime not in ("audio/ogg","audio/mp4","audio/mpeg"):raise HTTPException(400,"Invalid voice message")
        if kind in ("round","video") and mime!="video/mp4":raise HTTPException(400,"Invalid video message")
        if kind=="photo" and mime not in ("image/jpeg","image/png","image/webp"):raise HTTPException(400,"Invalid photo")
        aid=store_media(c,n,name,mime,raw)
        created=int(time.time())
        mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(n,peer,caption if kind in ("voice","round","photo","video") else caption or "📎 "+name,created)).lastrowid
        c.execute("INSERT INTO message_media VALUES (?,?)",(mid,aid))
        c.execute("INSERT INTO attachment_details VALUES (?,?,?,?,?)",(aid,kind,duration,width,height))
        if request_id:c.execute("INSERT INTO attachment_orders VALUES (?,?,?,?)",(n,request_id,mid,signature))
        c.commit()
    return {"id":mid,"attachment":aid,"created":created}

@app.post("/v1/attachments")
async def upload_attachment(request:Request,recipient:str,name:str="file",mime:str="application/octet-stream",kind:str="file",duration:int=0,width:int=0,height:int=0,request_id:str="",caption:str=""):
    if kind not in ("file","voice","round","photo","video") or not 0<=duration<=3600 or not 0<=width<=4096 or not 0<=height<=4096 or len(caption)>2048 or (request_id and not re.fullmatch(r"-?[0-9]{1,20}",request_id)):raise HTTPException(400,"Invalid attachment metadata")
    _,n=await run_in_threadpool(session,request)
    if not await run_in_threadpool(allow,"upload:"+n): raise HTTPException(429,"Too many uploads")
    peer=await run_in_threadpool(normalize_number,recipient)
    name=re.sub(r"[\x00-\x1f/\\]","_",name.strip())[:120] or "file"
    raw=await read_limited(request,MAX_MEDIA)
    return await run_in_threadpool(put_attachment,n,peer,name,mime,raw,kind,duration,width,height,request_id,caption)

def put_avatar(n,raw):
    mime=file_mime(raw,"")
    if mime not in ("image/jpeg","image/png","image/webp"): raise HTTPException(400,"Unsupported image")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM avatars WHERE number=?)",(n,))
        mid=store_media(c,n,"avatar",mime,raw)
        c.execute("INSERT INTO avatars VALUES (?,?) ON CONFLICT(number) DO UPDATE SET media_id=excluded.media_id",(n,mid))
        c.commit()
    return {"avatar":mid}

def room_media_item(c,row):
    item=dict(row)
    attachment=c.execute("""SELECT m.id,m.name,m.mime,m.size,d.kind,d.duration,d.width,d.height
        FROM room_message_media a JOIN media m ON m.id=a.media_id
        JOIN attachment_details d ON d.media_id=m.id WHERE a.message_id=?""",(item["id"],)).fetchone()
    item["attachment"]=dict(attachment) if attachment else None
    return item

def put_room_attachment(n,rid,name,declared,raw,kind,duration,width,height,request_id,caption):
    signature=hashlib.sha256(raw).hexdigest()+":"+json.dumps([rid,name,kind,duration,width,height,caption])
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        room=get_room(c,rid,n)
        if room["kind"]=="channel" and room["owner"]!=n: raise HTTPException(403,"Only owner can post")
        if request_id:
            prior=c.execute("""SELECT o.signature,m.id,m.created,a.media_id FROM room_attachment_orders o
                JOIN room_messages m ON m.id=o.message_id JOIN room_message_media a ON a.message_id=m.id
                WHERE o.sender=? AND o.request_id=?""",(n,request_id)).fetchone()
            if prior:
                if prior["signature"]!=signature: raise HTTPException(409,"Upload request mismatch")
                return {"id":prior["id"],"attachment":prior["media_id"],"created":prior["created"]}
        if len(caption)>1024 and not premium_status(c,n)["active"]:raise HTTPException(403,"PREMIUM_REQUIRED")
        if len(raw)>(48 if premium_status(c,n)["active"] else 24)*1024*1024:raise HTTPException(413,"File too large")
        mime=file_mime(raw,declared)
        if kind=="photo" and mime not in ("image/jpeg","image/png","image/webp"): raise HTTPException(400,"Invalid photo")
        if kind in ("video","round") and mime!="video/mp4": raise HTTPException(400,"Invalid video")
        if kind=="voice" and mime not in ("audio/ogg","audio/mp4","audio/mpeg"): raise HTTPException(400,"Invalid voice")
        asset=store_media(c,n,name,mime,raw)
        now=int(time.time())
        mid=c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(rid,n,caption if kind!="file" else caption or "📎 "+name,now)).lastrowid
        c.execute("INSERT INTO room_message_media VALUES (?,?)",(mid,asset))
        c.execute("INSERT INTO attachment_details VALUES (?,?,?,?,?)",(asset,kind,duration,width,height))
        if request_id: c.execute("INSERT INTO room_attachment_orders VALUES (?,?,?,?)",(n,request_id,mid,signature))
        c.commit()
        return {"id":mid,"attachment":asset,"created":now}

@app.post("/v1/rooms/{rid}/attachments")
async def upload_room_attachment(rid:str,request:Request,name:str="file",mime:str="application/octet-stream",kind:str="file",duration:int=0,width:int=0,height:int=0,request_id:str="",caption:str=""):
    if kind not in ("file","voice","round","photo","video") or not 0<=duration<=3600 or not 0<=width<=4096 or not 0<=height<=4096 or len(caption)>2048 or (request_id and not re.fullmatch(r"-?[0-9]{1,20}",request_id)):raise HTTPException(400,"Invalid attachment metadata")
    _,n=await run_in_threadpool(session,request)
    if not await run_in_threadpool(allow,"upload:"+n): raise HTTPException(429,"Too many uploads")
    name=re.sub(r"[\x00-\x1f/\\]","_",name.strip())[:120] or "file"
    raw=await read_limited(request,MAX_MEDIA)
    return await run_in_threadpool(put_room_attachment,n,rid,name,mime,raw,kind,duration,width,height,request_id,caption)

@app.put("/v1/avatar")
async def upload_avatar(request:Request):
    _,n=await run_in_threadpool(session,request)
    if not await run_in_threadpool(allow,"avatar:"+n): raise HTTPException(429,"Too many uploads")
    return await run_in_threadpool(put_avatar,n,await read_limited(request,MAX_AVATAR))

@app.delete("/v1/avatar")
def remove_avatar(request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM avatars WHERE number=?)",(n,))
        c.execute("DELETE FROM avatars WHERE number=?",(n,))
        c.commit()
    return {"ok":True}

@app.get("/v1/media/{mid}")
def get_media(mid:str,request:Request):
    _,n=session(request)
    with db() as c:
        row=c.execute("""SELECT m.* FROM media m WHERE m.id=? AND
        (EXISTS(SELECT 1 FROM avatars a WHERE a.media_id=m.id) OR EXISTS(
         SELECT 1 FROM message_media a JOIN messages t ON t.id=a.message_id
         WHERE a.media_id=m.id AND (t.sender=? OR t.recipient=?)
         AND NOT EXISTS(SELECT 1 FROM hidden_messages h WHERE h.owner=? AND h.message_id=t.id)) OR EXISTS(
         SELECT 1 FROM room_message_media a JOIN room_messages r ON r.id=a.message_id
         JOIN room_members member ON member.room_id=r.room_id WHERE a.media_id=m.id AND member.number=?))""",(mid,n,n,n,n)).fetchone()
        if not row:
            item=c.execute("SELECT s.owner,a.audience,a.expires,m.* FROM story_assets a JOIN stories s ON s.id=a.story_id JOIN media m ON m.id=a.media_id WHERE m.id=? AND a.expires>?",(mid,int(time.time()))).fetchone()
            if item and story_visible(c,n,item["owner"],item["audience"]): row=item
        if not row: raise HTTPException(404,"File not found")
        return Response(content=row["content"],media_type=row["mime"],headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff","Content-Disposition":"attachment"})

CATALOG={"heart":{"name":"Сердце","emoji":"💝","price":50},"bear":{"name":"Мишка","emoji":"🧸","price":100},"rose":{"name":"Роза","emoji":"🌹","price":75},"star":{"name":"Звезда","emoji":"🌟","price":150},"crystal":{"name":"Кристалл","emoji":"💎","price":250}}
CATALOG.update({"present":{"name":"Подарок","emoji":"🎁","price":100},"cake":{"name":"Торт","emoji":"🎂","price":120}})
GIFT_ART={"heart":"email_setup_heart","star":"star_reaction","crystal":"wallet_diamond_blue","present":"gift","cake":"cake"}
def memorial_animation(encoded, *, christmas=False, static_bear=False):
    # Convert the bundled, quantized memorial illustration into vector-only Lottie.
    import zlib
    from collections import defaultdict
    if hashlib.sha256(encoded.encode()).hexdigest()!=("fd1c8123c2638a877649ce6c6548d4a941024168d4ecd97c83d7d47330dd5dbd" if static_bear else "b5be965bcec518de9858c6bb55328967d8db5507da380d35285a39e20e5d502f" if christmas else "e3c9d7956124b6262594afb62e380944ab4c05b8a98d5d9c322a74811657e92b"):
        raise ValueError("Unexpected memorial image checksum")
    raw=zlib.decompress(base64.b64decode(encoded,validate=True))
    n,count=raw[:2]
    palette=raw[2:2+count*3]
    pixels=raw[2+count*3:]
    if (n,count)!=((160,64) if static_bear else (96,24)) or len(pixels)!=n*n or max(pixels)>=count:
        raise ValueError("Invalid memorial image")
    edges=[defaultdict(set) for _ in range(count)]
    for y in range(n):
        for x in range(n):
            color=pixels[y*n+x]
            if static_bear and color==0: continue
            e=edges[color]
            if y==0 or pixels[(y-1)*n+x]!=color: e[x,y].add((x+1,y))
            if x==n-1 or pixels[y*n+x+1]!=color: e[x+1,y].add((x+1,y+1))
            if y==n-1 or pixels[(y+1)*n+x]!=color: e[x+1,y+1].add((x,y+1))
            if x==0 or pixels[y*n+x-1]!=color: e[x,y+1].add((x,y))
    def prop(v): return {"a":0,"k":v}
    def transform(): return {"ty":"tr","p":prop([0,0]),"a":prop([0,0]),"s":prop([100,100]),"r":prop(0),"o":prop(100),"sk":prop(0),"sa":prop(0)}
    shapes=[]
    directions=[(1,0),(0,1),(-1,0),(0,-1)]
    for color,e in enumerate(edges):
        if christmas and color==0: continue
        paths=[]
        while e:
            start=min(e)
            prev=start
            cur=min(e[start])
            e[start].remove(cur)
            if not e[start]: del e[start]
            vertices=[start]
            while cur!=start:
                vertices.append(cur)
                direction=directions.index((cur[0]-prev[0],cur[1]-prev[1]))
                options=e[cur]
                nxt=min(options,key=lambda p:(directions.index((p[0]-cur[0],p[1]-cur[1]))-direction-1)%4)
                options.remove(nxt)
                if not options: del e[cur]
                prev,cur=cur,nxt
            v=[]
            for j,b in enumerate(vertices):
                a=vertices[j-1]
                c=vertices[(j+1)%len(vertices)]
                if (b[0]-a[0],b[1]-a[1])!=(c[0]-b[0],c[1]-b[1]):
                    v.append([round(b[0]*512/n,3),round(b[1]*512/n,3)])
            if len(v)>=3:
                paths.append({"ty":"sh","ks":prop({"i":[[0,0]]*len(v),"o":[[0,0]]*len(v),"v":v,"c":True})})
        if paths:
            rgba=[v/255 for v in palette[color*3:color*3+3]]+[1]
            shapes.append({"ty":"gr","it":paths+[{"ty":"fl","c":prop(rgba),"o":prop(100),"r":2},transform()]})
    animation={"v":"5.7.4","fr":30,"ip":0,"op":30,"w":512,"h":512,"nm":"Bananchik memorial","ddd":0,"assets":[],"layers":[{"ddd":0,"ind":1,"ty":4,"nm":"Memorial artwork","sr":1,"ks":{"o":prop(100),"r":prop(0),"p":prop([0,0,0]),"a":prop([0,0,0]),"s":prop([100,100,100])},"ao":0,"shapes":shapes,"ip":0,"op":30,"st":0,"bm":0}]}
    if static_bear:
        animation["nm"]="Christmas Bear static reference"
        animation["layers"][0]["nm"]="Christmas bear from supplied reference"
    elif christmas:
        animation["nm"]="Christmas Bear"
        animation["op"]=60
        layer=animation["layers"][0]
        layer.update(nm="Christmas bear from supplied reference",op=60)
        layer["ks"]["a"]=prop([256,256,0])
        layer["ks"]["p"]=prop([256,256,0])
        layer["ks"]["r"]={"a":1,"k":[{"t":0,"s":[0],"e":[-3],"i":{"x":[0.42],"y":[1]},"o":{"x":[0.58],"y":[0]}},{"t":15,"s":[-3],"e":[3],"i":{"x":[0.42],"y":[1]},"o":{"x":[0.58],"y":[0]}},{"t":45,"s":[3],"e":[0],"i":{"x":[0.42],"y":[1]},"o":{"x":[0.58],"y":[0]}},{"t":60,"s":[0]}]}
    data=gzip.compress(json.dumps(animation,separators=(",",":")).encode(),mtime=0)
    if len(data)>256*1024: raise ValueError("Artwork exceeds TGS size limit")
    return data

def seed_catalog(c):
    # Stable IDs 1..7 preserve legacy Android gift identifiers.
    c.execute("BEGIN IMMEDIATE")
    for index,(kind,item) in enumerate(CATALOG.items(),1):
        c.execute("INSERT OR IGNORE INTO catalog_gifts(id,kind,name,emoji,price,art) VALUES (?,?,?,?,?,?)",(index,kind,item["name"],item["emoji"],item["price"],GIFT_ART.get(kind,"")))
    art=Path(__file__).with_name("plush_pepe.json")
    if art.exists():
        data=gzip.compress(art.read_bytes(),mtime=0)
        asset=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.execute("INSERT OR IGNORE INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,asset) VALUES (?,?,?,?,?,?,?,?)",("plush-pepe","Plush Pepe","🐸",500,1000,"legendary",1,asset))
        # Apply the requested redesign exactly once, preserving later Admin edits.
        c.execute("CREATE TABLE IF NOT EXISTS catalog_migrations (name TEXT PRIMARY KEY)")
        applied=c.execute("INSERT OR IGNORE INTO catalog_migrations VALUES (?)",("plush-pepe-art-v3",)).rowcount
        if applied:
            c.execute("UPDATE catalog_gifts SET asset=? WHERE kind=?", (asset,"plush-pepe"))
            c.execute("INSERT INTO admin_audit(action,kind,created) VALUES (?,?,?)",("artwork.redesign.v3","plush-pepe",int(time.time())))
    # Import bundled upstream animations once; never overwrite later admin edits.
    manifests=[Path(__file__).with_name(name) for name in ("original_gifts.json","extra_gifts.json")]
    for manifest in manifests:
        if not manifest.exists(): continue
        c.execute("CREATE TABLE IF NOT EXISTS catalog_migrations (name TEXT PRIMARY KEY)")
        for kind, entry in json.loads(manifest.read_text()).items():
            migration="original-tgs-v1:"+kind
            if c.execute("SELECT 1 FROM catalog_migrations WHERE name=?",(migration,)).fetchone():
                continue
            if not c.execute("SELECT 1 FROM catalog_gifts WHERE kind=?",(kind,)).fetchone():
                spec=entry.get("catalog")
                if not spec: continue
                c.execute("INSERT INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled) VALUES (?,?,?,?,?,?,?)",
                          (kind,spec["name"],spec["emoji"],spec["price"],spec["supply"],spec["rarity"],0))
            data=base64.b64decode(entry["tgs"],validate=True)
            if len(data)>256*1024:
                raise ValueError("Oversized bundled gift")
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                raw=stream.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:
                raise ValueError("Oversized bundled animation")
            animation=json.loads(raw)
            if not isinstance(animation,dict) or animation.get("w")!=512 or animation.get("h")!=512 or not isinstance(animation.get("layers"),list):
                raise ValueError("Invalid bundled animation")
            asset=hashlib.sha256(data).hexdigest()
            c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
            c.execute("UPDATE catalog_gifts SET asset=? WHERE kind=?",(asset,kind))
            c.execute("INSERT INTO catalog_migrations VALUES (?)",(migration,))
    memorial=Path(__file__).with_name("bananchik_palette.b64")
    if memorial.is_file() and not c.execute("SELECT 1 FROM catalog_gifts WHERE kind='bananchik'").fetchone():
        data=memorial_animation(memorial.read_text().strip())
        asset=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.execute("INSERT OR IGNORE INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,asset) VALUES (?,?,?,?,?,?,?,?)",("bananchik","Бананчик","🕯️",15,0,"common",0,asset))
    christmas=Path(__file__).with_name("christmas_bear_static_palette.b64")
    c.execute("CREATE TABLE IF NOT EXISTS catalog_migrations (name TEXT PRIMARY KEY)")
    if christmas.is_file() and not c.execute("SELECT 1 FROM catalog_migrations WHERE name='christmas-bear-static-v3'").fetchone():
        data=memorial_animation(christmas.read_text().strip(),static_bear=True)
        asset=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.execute("INSERT OR IGNORE INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,asset) VALUES (?,?,?,?,?,?,?,?)",("christmas-bear","Новогодний мишка","🧸",50,0,"common",0,asset))
        c.execute("UPDATE catalog_gifts SET asset=? WHERE kind='christmas-bear'",(asset,))
        c.execute("INSERT INTO catalog_migrations VALUES (?)",("christmas-bear-static-v3",))
    charger=Path(__file__).with_name("tecno_charger.json")
    if charger.is_file() and not c.execute("SELECT 1 FROM catalog_gifts WHERE kind='tecno-charger'").fetchone():
        data=gzip.compress(charger.read_bytes(),mtime=0)
        asset=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.execute("INSERT OR IGNORE INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,asset) VALUES (?,?,?,?,?,?,?,?)",("tecno-charger","Зарядка TECNO","🔌",100,0,"common",0,asset))
    ai=Path(__file__).with_name("ai_hoshino.json")
    c.execute("CREATE TABLE IF NOT EXISTS catalog_migrations (name TEXT PRIMARY KEY)")
    if ai.is_file() and not c.execute("SELECT 1 FROM catalog_migrations WHERE name='ai-hoshino-art-v3'").fetchone():
        raw=ai.read_bytes()
        animation=json.loads(raw)
        if animation.get("w")!=512 or animation.get("h")!=512 or not animation.get("layers") or animation.get("assets"):
            raise ValueError("Invalid Ai Hoshino animation")
        data=gzip.compress(raw,mtime=0)
        if len(data)>64*1024: raise ValueError("Ai Hoshino TGS too large")
        asset=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.execute("INSERT OR IGNORE INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,asset) VALUES (?,?,?,?,?,?,?,?)",("ai-hoshino","Ai Hoshino","💖",250,0,"rare",0,asset))
        c.execute("UPDATE catalog_gifts SET asset=? WHERE kind='ai-hoshino'",(asset,))
        c.execute("INSERT INTO catalog_migrations VALUES (?)",("ai-hoshino-art-v3",))
        c.execute("INSERT INTO admin_audit(action,kind,created) VALUES (?,?,?)",("artwork.redesign.v3","ai-hoshino",int(time.time())))
    # Keep existing gifts and historical receipts renderable; retire from sale.
    c.execute("UPDATE catalog_gifts SET active=0 WHERE kind=\'bananchik\'")
    c.commit()

def catalog_item(row):
    d=dict(row)
    d["remaining"]=max(0,d["supply"]-d["issued"]) if d["supply"] else None
    d["gift_id"]=str(830000000000000000+d["id"]-1)
    if d["kind"] in NON_UPGRADABLE_GIFTS:d["upgrade_enabled"]=0
    d["upgrade_price"]=max(1,(d["price"]+1)//2) if d["upgrade_enabled"] and d["supply"]>0 and d["asset"] and d["kind"] in UPGRADE_MODEL_KINDS and Path(__file__).with_name("upgrade_models.json").exists() else 0
    return d

def catalog_rows(c,dynamic=False):
    return [catalog_item(x) for x in c.execute("SELECT * FROM catalog_gifts WHERE (?=1 OR id<=7) ORDER BY id",(int(dynamic),))]

ADMIN_KEY=os.getenv("TOXICGRAM_ADMIN_KEY","")
def admin_auth(request):
    scheme,_,value=request.headers.get("Authorization","").partition(" ")
    if len(ADMIN_KEY)<32: raise HTTPException(503,"Admin disabled")
    if scheme.lower()!="bearer" or len(value)>256 or not hmac.compare_digest(value.encode(),ADMIN_KEY.encode()):
        if not allow("admin:invalid"): raise HTTPException(429,"Too many attempts")
        raise HTTPException(401,"Unauthorized")

@app.get("/admin",response_class=HTMLResponse)
def admin_page():
    return HTMLResponse(Path(__file__).with_name("admin.html").read_text(encoding="utf-8"),headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})

@app.get("/admin/app.js")
def admin_js():
    return Response(Path(__file__).with_name("admin.js").read_text(encoding="utf-8"),media_type="application/javascript",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@app.get("/admin/style.css")
def admin_css():
    return Response(Path(__file__).with_name("admin.css").read_text(encoding="utf-8"),media_type="text/css",headers={"X-Content-Type-Options":"nosniff"})

class OfficialPost(BaseModel):
    text:str=Field(min_length=1,max_length=4000)
    request_id:str=Field(min_length=16,max_length=80)

@app.post("/v1/admin/official/posts")
def official_post(body:OfficialPost,request:Request):
    admin_auth(request)
    text=body.text.strip()
    if not text:raise HTTPException(400,"Empty message")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        prior=c.execute("SELECT body,message_id FROM official_posts WHERE request_id=?",(body.request_id,)).fetchone()
        if prior:
            if prior["body"]!=text:raise HTTPException(409,"Order mismatch")
            return {"id":prior["message_id"]}
        owner=c.execute("SELECT owner FROM rooms WHERE id=?",(OFFICIAL_ROOM,)).fetchone()[0]
        mid=c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(OFFICIAL_ROOM,owner,text,int(time.time()))).lastrowid
        c.execute("INSERT INTO official_posts VALUES (?,?,?)",(body.request_id,text,mid))
        c.commit()
        return {"id":mid}

class OfficialOwner(BaseModel):
    number:str=Field(max_length=40)

@app.put("/v1/admin/official/owner")
def official_owner(body:OfficialOwner,request:Request):
    admin_auth(request)
    n=normalize_number(body.number)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        c.execute("UPDATE rooms SET owner=? WHERE id=?",(n,OFFICIAL_ROOM))
        c.execute("INSERT OR IGNORE INTO room_members VALUES (?,?)",(OFFICIAL_ROOM,n))
        c.commit()
    return {"ok":True,"owner":n}

class OfficialDraw(BaseModel):
    kind:str=Field(min_length=1,max_length=24)
    request_id:str=Field(min_length=16,max_length=80)

@app.post("/v1/admin/official/draw")
def official_draw(body:OfficialDraw,request:Request):
    admin_auth(request)
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT kind,winner,gift_id FROM official_draws WHERE request_id=?",(body.request_id,)).fetchone()
        if old:
            if old["kind"]!=body.kind:raise HTTPException(409,"Order mismatch")
            return dict(old)
        item=c.execute("SELECT * FROM catalog_gifts WHERE kind=? AND active=1",(body.kind,)).fetchone()
        if not item or body.kind=="bananchik":raise HTTPException(404,"Gift unavailable")
        if item["supply"] and item["issued"]>=item["supply"]:raise HTTPException(410,"Sold out")
        eligible=c.execute("""SELECT d.number FROM activity_reward_days d JOIN activity_reward_optin o ON o.number=d.number
            JOIN registrations r ON r.number=d.number WHERE d.day=? AND d.seconds>=?
            AND NOT EXISTS(SELECT 1 FROM account_freezes f WHERE f.number=d.number)
            AND NOT EXISTS(SELECT 1 FROM official_draws w WHERE w.day=d.day AND w.winner=d.number)
            ORDER BY d.number""",(now//86400,REWARD_STEP)).fetchall()
        if not eligible:raise HTTPException(409,"No eligible participants")
        winner=secrets.choice(eligible)["number"]
        sender=c.execute("SELECT number FROM account_notice_sender WHERE id=1").fetchone()[0]
        gid=c.execute("INSERT INTO gifts(sender,recipient,kind,created,serial) VALUES (?,?,?,?,?)",(sender,winner,body.kind,now,secrets.token_hex(8))).lastrowid
        c.execute("UPDATE catalog_gifts SET issued=issued+1 WHERE id=?",(item["id"],))
        c.execute("INSERT INTO gift_numbers VALUES (?,?)",(gid,item["issued"]+1))
        c.execute("INSERT INTO gift_details(gift_id,visible,anonymous,message) VALUES (?,0,0,?)",(gid,"Приз бесплатного розыгрыша Powergram"))
        c.execute("INSERT INTO official_draws VALUES (?,?,?,?,?)",(body.request_id,now//86400,body.kind,winner,gid))
        c.execute("INSERT INTO room_messages(room_id,sender,body,created) VALUES (?,?,?,?)",(OFFICIAL_ROOM,sender,"Бесплатный розыгрыш завершён: "+item["name"]+". Победитель получил личное уведомление.",now))
        account_notice(c,winner,"Поздравляем! Вы выиграли подарок "+item["name"]+" в бесплатном розыгрыше Powergram.",now)
        c.commit()
    return {"kind":body.kind,"winner":winner,"gift_id":gid}

@app.get("/v1/admin/official/status")
def official_status(request:Request):
    admin_auth(request)
    with db() as c:
        return {"accounts":c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0],"registered":c.execute("SELECT COUNT(*) FROM registrations").fetchone()[0],"group":c.execute("SELECT COUNT(*) FROM room_members WHERE room_id=?",(COMMUNITY_ROOM,)).fetchone()[0],"channel":c.execute("SELECT COUNT(*) FROM room_members WHERE room_id=?",(OFFICIAL_ROOM,)).fetchone()[0]}

@app.get("/v1/admin/security")
def admin_security(request:Request):
    admin_auth(request)
    return {"workers":[s.snapshot() for s in shield_instances],"storage":"process-local"}


# Separate read-only operations dashboard; credentials stay in browser memory.
MONITOR_HTML="<!doctype html><html lang=\"ru\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>Powergram Monitor</title><link rel=\"stylesheet\" href=\"/monitor/style.css\"><body><main><header><div><small>POWERGRAM INFRASTRUCTURE</small><h1>Server Monitor</h1></div><span id=\"status\">Нет подключения</span></header><form id=\"login\"><label for=\"key\">Ключ администратора</label><input id=\"key\" type=\"password\" autocomplete=\"off\" required><button>Подключить</button></form><section id=\"dashboard\" hidden><div class=\"toolbar\"><span id=\"updated\"></span><button id=\"refresh\">Обновить</button><button id=\"logout\">Выйти</button></div><div id=\"metrics\" class=\"grid\"></div><article><h2>Нагрузка API</h2><canvas id=\"graph\" width=\"720\" height=\"180\" aria-label=\"График запросов\"></canvas><p>Запросов в секунду · последние 60 измерений</p></article><article><h2>Toxic Shield</h2><div id=\"shield\"></div></article><p class=\"note\">Данные процесса сбрасываются при перезапуске. Отсутствие ответа не доказывает DDoS. Настройки сервера не изменяются.</p></section><p id=\"error\" role=\"alert\"></p></main><script src=\"/monitor/app.js\" defer></script></body></html>"
MONITOR_CSS="*{box-sizing:border-box}body{margin:0;background:#10151e;color:#e9eff8;font:15px system-ui,sans-serif}main{max-width:1000px;margin:auto;padding:24px}header,.toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}small,.note,article p,#updated{color:#9caec4}h1{margin:6px 0 24px;font-size:32px}h2{font-size:18px}#status{background:#243247;padding:9px 14px;border-radius:20px}form{display:grid;gap:12px;max-width:420px;padding:24px;background:#192333;border-radius:16px}input,button{font:inherit;padding:12px;border:1px solid #435674;border-radius:9px;background:#202e42;color:#fff}button{cursor:pointer;background:#285ba2}button:disabled{opacity:.5}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:18px 0}article,.metric{background:#192333;border:1px solid #293b52;border-radius:14px;padding:16px;margin:12px 0}.metric{margin:0}.metric span{color:#a9bbd0;display:block}.metric strong{font-size:24px;display:block;margin-top:8px}canvas{width:100%;height:auto}#error{color:#ffacac}[hidden]{display:none!important}"
MONITOR_JS="\"use strict\";\nconst $=id=>document.getElementById(id);let key=\"\",timer=null,busy=false,epoch=0,last=null,history=[];\nfunction text(id,value){$(id).textContent=value;}\nfunction metric(label,value){const d=document.createElement(\"div\");d.className=\"metric\";const s=document.createElement(\"span\"),v=document.createElement(\"strong\");s.textContent=label;v.textContent=value;d.append(s,v);$(\"metrics\").append(d);}\nfunction graph(){const c=$(\"graph\"),g=c.getContext(\"2d\"),w=c.width,h=c.height;g.clearRect(0,0,w,h);g.strokeStyle=\"#354960\";for(let i=0;i<5;i++){g.beginPath();g.moveTo(0,10+i*(h-20)/4);g.lineTo(w,10+i*(h-20)/4);g.stroke();}const max=Math.max(1,...history);g.strokeStyle=\"#65a9ff\";g.lineWidth=3;g.beginPath();history.forEach((v,i)=>{const x=i*w/59,y=h-10-v/max*(h-20);i?g.lineTo(x,y):g.moveTo(x,y);});g.stroke();g.fillStyle=\"#b9cce2\";g.font=\"13px system-ui\";g.fillText(max.toFixed(1)+\" req/s\",8,16);}\nasync function refresh(){if(!key||busy)return;busy=true;const generation=epoch;const abort=new AbortController();const timeout=setTimeout(()=>abort.abort(),8000);try{const started=performance.now();const r=await fetch(\"/v1/admin/monitor\",{headers:{Authorization:\"Bearer \"+key},cache:\"no-store\",signal:abort.signal});if(generation!==epoch)return;if(r.status===401){logout();throw Error(\"Неверный ключ администратора\");}if(!r.ok)throw Error(\"HTTP \"+r.status);const d=await r.json();if(generation!==epoch)return;const ms=Math.round(performance.now()-started),now=performance.now();const s=d.shield;const rate=last&&s.accepted>=last.count&&s.uptime_seconds>=last.uptime?(s.accepted-last.count)/Math.max(.1,(now-last.time)/1000):0;last={count:s.accepted,time:now,uptime:s.uptime_seconds};history.push(rate);if(history.length>60)history.shift();$(\"metrics\").replaceChildren();metric(\"API\",\"Доступен\");metric(\"Задержка\",ms+\" мс\");metric(\"CPU процесса\",d.cpu_percent==null?\"—\":d.cpu_percent+\"%\");metric(\"RAM процесса\",d.rss_mb==null?\"—\":d.rss_mb+\" МБ\");metric(\"Свободно на диске\",d.disk_free_mb+\" МБ\");metric(\"База данных\",d.db_ok?\"Доступна\":\"Ошибка\");metric(\"Запросы / сек\",rate.toFixed(1));metric(\"Активные запросы\",s.inflight);metric(\"Загрузки\",s.uploads);metric(\"Аптайм\",Math.floor(s.uptime_seconds/60)+\" мин\");metric(\"Запросы приняты\",s.accepted);metric(\"Отклонения\",Object.values(s.rejected).reduce((a,b)=>a+b,0));text(\"shield\",\"Версия \"+s.version+\" · \"+(s.pressure?\"Повышенная нагрузка\":\"Обычный режим\")+\" · HTTP: \"+(Object.entries(s.rejected).map(([k,v])=>k+\": \"+v).join(\", \")||\"нет отклонений\")+\" · Бот: \"+(d.bot_configured?\"настроен\":\"не настроен\"));graph();text(\"status\",\"ONLINE\");text(\"updated\",\"Обновлено \"+new Date().toLocaleTimeString());text(\"error\",\"\");$(\"login\").hidden=true;$(\"dashboard\").hidden=false;}catch(e){if(generation===epoch||!key){text(\"status\",\"Нет актуальных данных\");text(\"error\",e.message||\"Ошибка подключения\");}}finally{clearTimeout(timeout);busy=false;}}\nfunction logout(){epoch++;key=\"\";clearInterval(timer);timer=null;last=null;history=[];$(\"login\").hidden=false;$(\"dashboard\").hidden=true;$(\"key\").value=\"\";text(\"status\",\"Нет подключения\");text(\"error\",\"\");}\n$(\"login\").addEventListener(\"submit\",e=>{e.preventDefault();epoch++;key=$(\"key\").value;$(\"key\").value=\"\";clearInterval(timer);refresh();timer=setInterval(refresh,5000);});$(\"logout\").addEventListener(\"click\",logout);$(\"refresh\").addEventListener(\"click\",refresh);"
@app.get("/monitor",response_class=HTMLResponse)
def monitor_page():
    return HTMLResponse(MONITOR_HTML,headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'","Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff"})

@app.get("/monitor/style.css")
def monitor_css():
    return Response(MONITOR_CSS,media_type="text/css",headers={"X-Content-Type-Options":"nosniff"})

@app.get("/monitor/app.js")
def monitor_js():
    return Response(MONITOR_JS,media_type="application/javascript",headers={"X-Content-Type-Options":"nosniff"})

_monitor_cpu_sample=None
_monitor_lock=threading.Lock()

@app.get("/v1/admin/monitor")
def monitor_stats(request:Request):
    import shutil
    from fastapi.responses import JSONResponse
    admin_auth(request)
    global _monitor_cpu_sample
    with _monitor_lock:
        now=time.monotonic()
        cpu=time.process_time()
        previous=_monitor_cpu_sample
        percent=None
        if previous and now-previous[0]>=1:
            percent=round(100*(cpu-previous[1])/(now-previous[0]),1)
        if previous is None or now-previous[0]>=1:
            _monitor_cpu_sample=(now,cpu)
    rss=None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss=round(int(line.split()[1])/1024,1)
                break
    except (OSError,ValueError):
        pass
    healthy=False
    try:
        with sqlite3.connect(DB,timeout=0.5) as conn:
            healthy=conn.execute("SELECT 1").fetchone()[0]==1
    except sqlite3.Error:
        pass
    disk=shutil.disk_usage(Path(DB).parent)
    shield=shield_instances[0].snapshot() if shield_instances else {"version":"unknown","accepted":0,"rejected":{},"inflight":0,"uploads":0,"uptime_seconds":0,"pressure":False}
    return JSONResponse({"cpu_percent":percent,"rss_mb":rss,"disk_free_mb":round(disk.free/1048576),"db_ok":healthy,"bot_configured":bool(TOKEN),"shield":shield},headers={"Cache-Control":"no-store"})

@app.get("/v1/admin/catalog")
def admin_catalog(request:Request):
    admin_auth(request)
    with db() as c:
        return {"catalog":catalog_rows(c,True),"stats":{"users":c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0],"gifts":c.execute("SELECT COUNT(*) FROM gifts").fetchone()[0],"stars":c.execute("SELECT COALESCE(SUM(balance),0) FROM wallets").fetchone()[0]}}


# Admin access is separate from ordinary user sessions. Never include bot IDs,
# login codes, access tokens, private messages or contact lists in the admin UI.
ADMIN_USER_SELECT = """
SELECT a.number, COALESCE(p.name,ph.phone,a.number) AS name,
       COALESCE(ph.phone,'') AS phone,COALESCE(pd.username,'') AS username,
       COALESCE(pd.bio,'') AS bio,COALESCE(av.media_id,'') AS avatar,
       COALESCE(w.balance,1000) AS balance, COALESCE(gw.balance,0) AS gram_milli,
       CASE WHEN f.number IS NULL THEN 0 ELSE 1 END AS frozen,
       COALESCE(f.reason,'') AS freeze_reason,COALESCE(f.created,0) AS frozen_at,
       COALESCE(v.title,'') AS verification_title, COALESCE(v.description,'') AS verification_description, COALESCE(v.symbol,0) AS verification_symbol, COALESCE(v.color,0) AS verification_color,
       (SELECT COUNT(*) FROM gifts g WHERE g.recipient=a.number) AS gift_count
FROM accounts a LEFT JOIN profiles p ON p.number=a.number
LEFT JOIN phone_aliases ph ON ph.number=a.number
LEFT JOIN profile_details pd ON pd.number=a.number
LEFT JOIN avatars av ON av.number=a.number
LEFT JOIN wallets w ON w.number=a.number
LEFT JOIN gram_wallets gw ON gw.number=a.number
LEFT JOIN account_freezes f ON f.number=a.number
LEFT JOIN user_verifications v ON v.number=a.number
"""

@app.get("/v1/admin/users")
def admin_users(request:Request,q:str="",after:str="",limit:int=30):
    admin_auth(request)
    limit=max(1,min(100,limit))
    term=q.strip()[:100].lstrip("@").lower()
    with db() as c:
        rows=c.execute(ADMIN_USER_SELECT+"""
        WHERE a.number>? AND (?='' OR instr(lower(a.number),?)>0 OR
        instr(lower(COALESCE(p.name,'')),?)>0 OR
        instr(lower(COALESCE(pd.username,'')),?)>0 OR
        instr(COALESCE(ph.phone,''),?)>0)
        ORDER BY a.number LIMIT ?
        """,(after[:40],term,term,term,term,term,limit+1)).fetchall()
    return {"users":[dict(x) for x in rows[:limit]],"next":rows[limit-1]["number"] if len(rows)>limit else ""}

@app.get("/v1/admin/users/{number}")
def admin_user(number:str,request:Request):
    admin_auth(request)
    with db() as c:
        user=c.execute(ADMIN_USER_SELECT+" WHERE a.number=?",(number,)).fetchone()
        if not user: raise HTTPException(404,"Account not found")
        gifts=c.execute("""SELECT g.id,g.kind,g.serial,g.created,gn.num,
          COALESCE(cg.name,g.kind) AS name,COALESCE(cg.emoji,'') AS emoji,
          COALESCE(d.visible,0) AS visible
          FROM gifts g LEFT JOIN gift_numbers gn ON gn.gift_id=g.id
          LEFT JOIN catalog_gifts cg ON cg.kind=g.kind
          LEFT JOIN gift_details d ON d.gift_id=g.id
          WHERE g.recipient=? ORDER BY g.id DESC LIMIT 100""",(number,)).fetchall()
        audit=c.execute("SELECT action,detail,reason,created FROM admin_user_actions WHERE number=? ORDER BY id DESC LIMIT 50",(number,)).fetchall()
    return {"user":dict(user),"gifts":[dict(x) for x in gifts],"audit":[dict(x) for x in audit]}

@app.get("/v1/admin/users/{number}/avatar")
def admin_avatar(number:str,request:Request):
    admin_auth(request)
    with db() as c:
        row=c.execute("SELECT m.mime,m.content FROM avatars a JOIN media m ON m.id=a.media_id WHERE a.number=?",(number,)).fetchone()
    if not row or row["mime"] not in ("image/jpeg","image/png","image/webp"): raise HTTPException(404,"Avatar not found")
    return Response(row["content"],media_type=row["mime"],headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

class AdminAction(BaseModel):
    request_id:str=Field(pattern=r"^[a-f0-9-]{16,64}$")
    reason:str=Field(min_length=1,max_length=250)

class AdminStars(AdminAction):
    delta:int=Field(ge=-100000000,le=100000000)

class AdminGift(AdminAction):
    kind:str=Field(min_length=1,max_length=24)

class AdminFreeze(AdminAction):
    frozen:bool

def admin_replay(c,number,action,body):
    sig=hashlib.sha256(json.dumps([number,action,body.model_dump()],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    prev=c.execute("SELECT signature,result FROM admin_user_requests WHERE request_id=?",(body.request_id,)).fetchone()
    if prev and prev["signature"]!=sig: raise HTTPException(409,"Request ID already used")
    return sig,json.loads(prev["result"]) if prev else None

def admin_finish(c,number,action,body,sig,result):
    c.execute("INSERT INTO admin_user_actions(number,action,detail,reason,created) VALUES (?,?,?,?,?)",(number,action,json.dumps(result,ensure_ascii=False),body.reason.strip(),int(time.time())))
    c.execute("INSERT INTO admin_user_requests VALUES (?,?,?)",(body.request_id,sig,json.dumps(result,ensure_ascii=False)))
    c.commit()
    return result

class AdminVerification(AdminAction):
    enabled:bool
    title:str=Field(default="",max_length=64)
    description:str=Field(default="",max_length=250)
    symbol:int=Field(default=0,ge=0,le=5)
    color:int=Field(default=0,ge=0,le=5)

@app.post("/v1/admin/users/{number}/verification")
def admin_verification(number:str,body:AdminVerification,request:Request):
    admin_auth(request)
    if not body.reason.strip() or (body.enabled and not body.title.strip()): raise HTTPException(400,"Specify verification title and reason")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,number)
        sig,prev=admin_replay(c,number,"verification.set",body)
        if prev is not None: return prev
        if body.enabled:
            c.execute("INSERT OR REPLACE INTO user_verifications VALUES (?,?,?,?,?)",(number,body.title.strip(),body.description.strip(),body.symbol,body.color))
        else:
            c.execute("DELETE FROM user_verifications WHERE number=?",(number,))
        return admin_finish(c,number,"verification.set",body,sig,{"ok":True,"enabled":body.enabled,"title":body.title.strip(),"symbol":body.symbol,"color":body.color})

@app.post("/v1/admin/users/{number}/stars")
def admin_stars(number:str,body:AdminStars,request:Request):
    admin_auth(request)
    if not body.delta or not body.reason.strip(): raise HTTPException(400,"Specify amount and reason")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,number)
        sig,prev=admin_replay(c,number,"stars.adjust",body)
        if prev is not None: return prev
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(number,))
        before=c.execute("SELECT balance FROM wallets WHERE number=?",(number,)).fetchone()[0]
        after=before+body.delta
        if not 0<=after<=1000000000: raise HTTPException(409,"Balance outside allowed range")
        c.execute("UPDATE wallets SET balance=? WHERE number=?",(after,number))
        return admin_finish(c,number,"stars.adjust",body,sig,{"ok":True,"before":before,"delta":body.delta,"balance":after})

@app.post("/v1/admin/users/{number}/gift")
def admin_grant_gift(number:str,body:AdminGift,request:Request):
    admin_auth(request)
    if not body.reason.strip(): raise HTTPException(400,"Specify reason")
    if body.kind=="bananchik": raise HTTPException(410,"Gift retired")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,number)
        sig,prev=admin_replay(c,number,"gift.grant",body)
        if prev is not None: return prev
        item=c.execute("SELECT * FROM catalog_gifts WHERE kind=?",(body.kind,)).fetchone()
        if not item: raise HTTPException(404,"Gift not found")
        if item["supply"] and item["issued"]>=item["supply"]: raise HTTPException(410,"Sold out")
        serial=secrets.token_hex(8)
        # No wallet debit; the administrative sender is intentionally anonymous.
        gid=c.execute("INSERT INTO gifts(sender,recipient,kind,created,serial) VALUES (?,?,?,?,?)",("ADMIN",number,body.kind,int(time.time()),serial)).lastrowid
        num=item["issued"]+1
        c.execute("UPDATE catalog_gifts SET issued=issued+1 WHERE id=?",(item["id"],))
        c.execute("INSERT INTO gift_numbers VALUES (?,?)",(gid,num))
        c.execute("INSERT INTO gift_details(gift_id,visible,anonymous,message) VALUES (?,0,1,?)",(gid,"Powergram"))
        return admin_finish(c,number,"gift.grant",body,sig,{"ok":True,"kind":body.kind,"gift_id":gid,"serial":serial,"num":num})

@app.post("/v1/admin/users/{number}/freeze")
def admin_freeze(number:str,body:AdminFreeze,request:Request):
    admin_auth(request)
    if not body.reason.strip(): raise HTTPException(400,"Specify reason")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,number)
        action="account.freeze" if body.frozen else "account.unfreeze"
        sig,prev=admin_replay(c,number,action,body)
        if prev is not None: return prev
        if not c.execute("SELECT 1 FROM accounts WHERE number=?",(number,)).fetchone(): raise HTTPException(404,"Account not found")
        previous=freeze_status(c,number)
        now=int(time.time())
        if body.frozen:
            c.execute("INSERT INTO account_freezes VALUES (?,?,?) ON CONFLICT(number) DO UPDATE SET reason=excluded.reason,created=excluded.created",(number,body.reason.strip(),now))
            c.execute("UPDATE accounts SET code_hash=NULL,expires=0,attempts=0,issued=0 WHERE number=?",(number,))
            c.execute("UPDATE premium_subscriptions SET renew=0 WHERE number=?",(number,))
            if not previous["frozen"] or previous["reason"]!=body.reason.strip():
                account_notice(c,number,"❄️ Ваш аккаунт заморожен\n\nВаш аккаунт Powergram ограничен. Вы можете читать сообщения, но не можете отправлять их, изменять профиль, создавать чаты или тратить звёзды.\n\nПричина: "+body.reason.strip()+"\n\nЕсли вы считаете, что произошла ошибка, обратитесь к администратору Powergram.",now)
        else:
            c.execute("DELETE FROM account_freezes WHERE number=?",(number,))
            c.execute("UPDATE accounts SET issued=0 WHERE number=?",(number,))
            if previous["frozen"]:
                account_notice(c,number,"✅ Ваш аккаунт разморожен\n\nОграничения сняты. Вы снова можете пользоваться Powergram.",now)
        return admin_finish(c,number,action,body,sig,{"ok":True,"frozen":body.frozen,"notification_sent":True})

class CatalogEdit(BaseModel):
    kind:str=Field(pattern=r"^[a-z0-9][a-z0-9-]{0,23}$")
    name:str=Field(min_length=1,max_length=64)
    emoji:str=Field(default="",max_length=16)
    price:int=Field(ge=1,le=100000000)
    supply:int=Field(default=0,ge=0,le=100000000)
    rarity:str=Field(default="common",pattern=r"^(common|rare|epic|legendary)$")
    upgrade_enabled:bool=False
    active:bool=True
    asset:str=Field(default="",pattern=r"^(|[a-f0-9]{64})$")

@app.put("/v1/admin/catalog")
def edit_catalog(body:CatalogEdit,request:Request):
    admin_auth(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT * FROM catalog_gifts WHERE kind=?",(body.kind,)).fetchone()
        if not old and c.execute("SELECT COUNT(*) FROM catalog_gifts").fetchone()[0]>=200: raise HTTPException(409,"Catalog limit")
        if body.asset and not c.execute("SELECT 1 FROM gift_art WHERE id=?",(body.asset,)).fetchone(): raise HTTPException(400,"Unknown artwork")
        if not body.asset and (not old or not old["art"]) and body.active: raise HTTPException(400,"Artwork required")
        if old and body.supply and body.supply<old["issued"]: raise HTTPException(409,"Supply below issued count")
        if old:
            c.execute("UPDATE catalog_gifts SET name=?,emoji=?,price=?,supply=?,rarity=?,upgrade_enabled=?,active=?,asset=? WHERE kind=?",(body.name,body.emoji,body.price,body.supply,body.rarity,int(body.upgrade_enabled),int(body.active),body.asset,body.kind))
        else:
            c.execute("INSERT INTO catalog_gifts(kind,name,emoji,price,supply,rarity,upgrade_enabled,active,asset) VALUES (?,?,?,?,?,?,?,?,?)",(body.kind,body.name,body.emoji,body.price,body.supply,body.rarity,int(body.upgrade_enabled),int(body.active),body.asset))
        c.execute("INSERT INTO admin_audit(action,kind,created) VALUES (?,?,?)",("catalog.update",body.kind,int(time.time())))
        c.commit()
    return {"ok":True}

@app.post("/v1/admin/art")
async def upload_gift_art(request:Request):
    admin_auth(request)
    raw=await read_limited(request,256*1024)
    try:
        if raw[:2]==b"\x1f\x8b":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: raw=f.read(1024*1024+1)
        if len(raw)>1024*1024: raise ValueError()
        obj=json.loads(raw)
        if not isinstance(obj,dict) or obj.get("w")!=512 or obj.get("h")!=512 or not 1<=obj.get("fr",0)<=60 or not 0<obj.get("op",0)-obj.get("ip",0)<=180 or not isinstance(obj.get("layers"),list) or not 1<=len(obj["layers"])<=100 or obj.get("assets"): raise ValueError()
        # Only self-contained vector animations; no external resources or expression strings.
        def check(x,depth=0):
            if depth>40: raise ValueError()
            if isinstance(x,dict):
                if x.get("ty")==2 or "u" in x or "x" in x and isinstance(x["x"],str): raise ValueError()
                for v in x.values(): check(v,depth+1)
            elif isinstance(x,list):
                for v in x: check(v,depth+1)
        check(obj)
        data=gzip.compress(json.dumps(obj,separators=(",",":"),allow_nan=False).encode(),mtime=0)
        if len(data)>256*1024: raise ValueError()
    except Exception: raise HTTPException(400,"Use self-contained 512x512 vector Lottie JSON or TGS, maximum 180 frames")
    asset=hashlib.sha256(data).hexdigest()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COALESCE(SUM(length(data)),0) FROM gift_art").fetchone()[0]+len(data)>32*1024*1024: raise HTTPException(409,"Artwork storage limit")
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,data))
        c.commit()
    return {"asset":asset}

@app.get("/v1/gift-art/{asset}")
def gift_art(asset:str):
    if not re.fullmatch(r"[a-f0-9]{64}",asset): raise HTTPException(404)
    with db() as c:
        symbols={x["asset"] for x in upgrade_symbols()}
        row=c.execute("SELECT data FROM gift_art WHERE id=? AND (EXISTS(SELECT 1 FROM catalog_gifts WHERE asset=?) OR EXISTS(SELECT 1 FROM upgrade_model_catalog WHERE asset=?) OR EXISTS(SELECT 1 FROM upgrade_family_attributes WHERE asset=?) OR ? OR EXISTS(SELECT 1 FROM gift_upgrades WHERE json_extract(attributes,\'$.symbol.asset\')=?))",(asset,asset,asset,asset,int(asset in symbols),asset)).fetchone()
    if not row: raise HTTPException(404)
    return Response(row["data"],media_type="application/x-tgsticker",headers={"Cache-Control":"public,max-age=31536000,immutable","X-Content-Type-Options":"nosniff"})

class GiftSend(BaseModel):
    recipient:str=Field(max_length=40)
    kind:str=Field(max_length=24)
    request_id:str=Field(default="",max_length=80)
    anonymous:bool=False
    message:str=Field(default="",max_length=250)
    expected_price:int|None=Field(default=None,ge=1)

def gift_receipt(c,mid):
    row=c.execute("""SELECT g.kind,r.price AS paid_price,d.message,d.anonymous,d.visible,cg.*
        FROM gift_receipts r JOIN gifts g ON g.id=r.gift_id
        JOIN gift_details d ON d.gift_id=g.id JOIN catalog_gifts cg ON cg.kind=g.kind
        WHERE r.message_id=?""",(mid,)).fetchone()
    if not row: return None
    result=catalog_item(row)
    result["price"]=row["paid_price"]
    return result

def gift_row(row,own,c):
    item=dict(row)
    last=c.execute("SELECT sender,version FROM gift_transfers WHERE gift_id=? ORDER BY version DESC LIMIT 1",(item["id"],)).fetchone()
    if last:
        # Keep the original purchase receipt intact; don't disclose its private note
        # or anonymous purchaser to the new owner.
        item["sender"]=last["sender"]
        item["anonymous"]=0
        item["message"]=""
    if item.get("anonymous") or not own: item.pop("sender",None)
    if own:item["transfer_version"]=last["version"] if last else 0
    item["collectible"]=collectible_gift(c,item["id"])
    if item["collectible"]:item["convert_stars"]=0
    return item

@app.get("/v1/users/{number}/gifts")
def profile_gifts(number:str,request:Request):
    _,n=session(request);peer=normalize_number(number)
    with db() as c:
        require_peer(c,peer)
        if peer!=n and c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone(): raise HTTPException(403,"Gift collection unavailable")
        rows=c.execute("""SELECT g.id,g.kind,g.serial,g.created,g.sender,COALESCE(d.visible,0) AS visible,
        COALESCE(d.anonymous,0) AS anonymous,COALESCE(d.message,'') AS message,gn.num AS num,COALESCE((SELECT MAX(price) FROM gift_receipts WHERE gift_id=g.id),0)/2 AS convert_stars FROM gifts g LEFT JOIN gift_numbers gn ON gn.gift_id=g.id
        LEFT JOIN gift_details d ON d.gift_id=g.id WHERE g.recipient=? AND NOT EXISTS(SELECT 1 FROM gift_sales sale WHERE sale.gift_id=g.id) AND (?=1 OR d.visible=1)
        ORDER BY g.id DESC""",(peer,int(peer==n))).fetchall()
        return {"received":[gift_row(x,peer==n,c) for x in rows]}

class GiftTransfer(BaseModel):
    recipient:str=Field(max_length=40)
    request_id:str=Field(min_length=16,max_length=80)
    expected_version:int=Field(ge=0,strict=True)

def gift_transfer_notice(c,mid,viewer):
    row=c.execute("SELECT gift_id,sender,recipient,title,sender_name,recipient_name,version FROM gift_transfers WHERE message_id=?",(mid,)).fetchone()
    if not row:return None
    item=dict(row)
    snapshot=c.execute("SELECT collectible,catalog_id FROM gift_transfer_cards WHERE message_id=?",(mid,)).fetchone()
    if snapshot:
        item["collectible"]=json.loads(snapshot["collectible"])
        item["catalog_gift_id"]=str(830000000000000000+snapshot["catalog_id"]-1)
    else:
        # Legacy receipts: upgrades are immutable. Match the exact recorded title
        # and number so a later upgrade cannot turn a normal transfer into an NFT.
        data=collectible_gift(c,row["gift_id"])
        if data and row["title"]==f'{data["title"]} #{data["num"]}':
            catalog=c.execute("SELECT id FROM catalog_gifts WHERE kind=?",(data["kind"],)).fetchone()
            if catalog:
                item["collectible"]=data
                item["catalog_gift_id"]=str(830000000000000000+catalog["id"]-1)
    if viewer==row["sender"]:
        item["text"]=f'🎁 Вы передали подарок «{row["title"]}» пользователю {row["recipient_name"]}.'
    else:
        item["text"]=f'🎁 {row["sender_name"]} передал(а) вам подарок «{row["title"]}».'
    return item

@app.get("/v1/gifts/unique/{slug}")
def unique_gift_details(slug:str,request:Request):
    _,n=session(request)
    if not re.fullmatch(r"[a-z0-9-]{1,80}-[0-9]{1,12}",slug):raise HTTPException(404,"Gift not found")
    kind,num=slug.rsplit("-",1)
    with db() as c:
        row=c.execute("""SELECT u.gift_id,u.attributes,g.recipient,cg.id AS catalog_id,COALESCE(d.visible,0) AS visible
            FROM gift_upgrades u JOIN gifts g ON g.id=u.gift_id JOIN catalog_gifts cg ON cg.kind=g.kind
            LEFT JOIN gift_details d ON d.gift_id=g.id WHERE u.kind=? AND u.num=?""",(kind,int(num))).fetchone()
        if not row:raise HTTPException(404,"Gift not found")
        owner=row["recipient"]
        participant=c.execute("SELECT 1 FROM gift_transfers WHERE gift_id=? AND (sender=? OR recipient=?)",(row["gift_id"],n,n)).fetchone()
        blocked=c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,owner,owner,n)).fetchone()
        if owner!=n and not participant and (not row["visible"] or blocked):raise HTTPException(404,"Gift not found")
        # A previous holder may see the NFT but not the identity of a later
        # private owner, unless directly involved in that latest transfer.
        latest=c.execute("SELECT sender,recipient FROM gift_transfers WHERE gift_id=? ORDER BY version DESC LIMIT 1",(row["gift_id"],)).fetchone()
        reveal=owner==n or (not blocked and (row["visible"] or (latest and n in (latest["sender"],latest["recipient"]))))
        data=json.loads(row["attributes"])
        catalog_id=str(830000000000000000+row["catalog_id"]-1)
    return {"collectible":data,"catalog_gift_id":catalog_id,"owner":public_profile(owner,own=owner==n) if reveal else None}

@app.post("/v1/gifts/{gid}/transfer")
def transfer_gift(gid:int,body:GiftTransfer,request:Request):
    _,n=session(request)
    peer=normalize_number(body.recipient)
    if peer==n:raise HTTPException(400,"GIFT_TRANSFER_SELF")
    if not allow("gift-transfer:"+n):raise HTTPException(429,"Too many requests")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        prior=c.execute("SELECT * FROM gift_transfers WHERE sender=? AND request_id=?",(n,body.request_id)).fetchone()
        if prior:
            if prior["gift_id"]!=gid or prior["recipient"]!=peer or prior["version"]!=body.expected_version+1:raise HTTPException(409,"Order mismatch")
            return {"ok":True,"gift_id":gid,"message_id":prior["message_id"],"version":prior["version"]}
        row=upgrade_owned(c,gid,n)
        money_active(c,peer)
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone():
            raise HTTPException(403,"Gift unavailable")
        version=c.execute("SELECT COALESCE(MAX(version),0) FROM gift_transfers WHERE gift_id=?",(gid,)).fetchone()[0]
        if version!=body.expected_version:raise HTTPException(409,"GIFT_OWNERSHIP_CHANGED")
        title=c.execute("SELECT name FROM catalog_gifts WHERE kind=?",(row["kind"],)).fetchone()
        title=title["name"] if title else row["kind"]
        collectible=collectible_gift(c,gid)
        if collectible:title=f'{collectible["title"]} #{collectible["num"]}'
        def name(number):
            p=c.execute("SELECT name FROM profiles WHERE number=?",(number,)).fetchone()
            return (p["name"] if p else number) or number
        sender_name,recipient_name=name(n),name(peer)
        now=int(time.time())
        c.execute("UPDATE gifts SET recipient=? WHERE id=? AND recipient=?",(peer,gid,n))
        # New owner chooses whether to display the gift publicly.
        c.execute("INSERT INTO gift_details(gift_id,visible) VALUES (?,0) ON CONFLICT(gift_id) DO UPDATE SET visible=0",(gid,))
        text=f'🎁 {sender_name} передал(а) подарок «{title}» пользователю {recipient_name}.'
        mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(n,peer,text,now)).lastrowid
        c.execute("INSERT INTO gift_transfers VALUES (?,?,?,?,?,?,?,?,?)",(mid,gid,n,peer,body.request_id,version+1,title,sender_name,recipient_name))
        if collectible:
            catalog=c.execute("SELECT id FROM catalog_gifts WHERE kind=?",(row["kind"],)).fetchone()
            if catalog:c.execute("INSERT INTO gift_transfer_cards VALUES (?,?,?)",(mid,json.dumps(collectible,ensure_ascii=False),catalog["id"]))
        c.commit()
    return {"ok":True,"gift_id":gid,"message_id":mid,"version":version+1}

class GiftVisibility(BaseModel):
    visible:bool

@app.put("/v1/gifts/{gid}/visibility")
def gift_visibility(gid:int,body:GiftVisibility,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM gifts WHERE id=? AND recipient=? AND NOT EXISTS(SELECT 1 FROM gift_sales sale WHERE sale.gift_id=gifts.id)",(gid,n)).fetchone(): raise HTTPException(404,"Gift not found")
        c.execute("INSERT INTO gift_details(gift_id,visible) VALUES (?,?) ON CONFLICT(gift_id) DO UPDATE SET visible=excluded.visible",(gid,int(body.visible)))
        c.commit()
    return {"ok":True}

@app.get("/v1/gifts")
def gift_catalog(request:Request,dynamic:bool=False):
    _,n=session(request)
    with db() as c:
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(n,))
        balance=c.execute("SELECT balance FROM wallets WHERE number=?",(n,)).fetchone()[0]
        rows=c.execute("SELECT id,kind,serial,created FROM gifts WHERE recipient=? AND NOT EXISTS(SELECT 1 FROM gift_sales sale WHERE sale.gift_id=gifts.id) ORDER BY id DESC",(n,)).fetchall()
        catalog=catalog_rows(c,dynamic)
        return {"balance":balance,"catalog":catalog,"received":[gift_row(x,True,c) for x in rows]}

@app.post("/v1/gifts")
def send_gift(body:GiftSend,request:Request):
    _,n=session(request)
    peer=normalize_number(body.recipient)
    if not allow("gift:"+n): raise HTTPException(429,"Too many requests")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        require_peer(c,peer)
        if body.request_id:
            prior=c.execute("SELECT g.serial,g.kind,COALESCE((SELECT sender FROM gift_transfers tr WHERE tr.gift_id=g.id ORDER BY version LIMIT 1),g.recipient) AS recipient FROM gift_orders o JOIN gifts g ON g.id=o.gift_id WHERE o.sender=? AND o.request_id=?",(n,body.request_id)).fetchone()
            if prior:
                if prior["kind"]!=body.kind or prior["recipient"]!=peer: raise HTTPException(409,"Order mismatch")
                c.commit()
                return {"serial":prior["serial"]}
        item=c.execute("SELECT * FROM catalog_gifts WHERE kind=?",(body.kind,)).fetchone()
        if not item or not item["active"]: raise HTTPException(400,"Gift unavailable")
        if body.expected_price is not None and body.expected_price!=item["price"]: raise HTTPException(412,"Price changed")
        if item["supply"] and item["issued"]>=item["supply"]: raise HTTPException(410,"Sold out")
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone(): raise HTTPException(403,"Gift unavailable")
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(n,))
        changed=c.execute("UPDATE wallets SET balance=balance-? WHERE number=? AND balance>=?",(item["price"],n,item["price"])).rowcount
        if not changed: raise HTTPException(409,"Not enough demo stars")
        serial=secrets.token_hex(8)
        gid=c.execute("INSERT INTO gifts(sender,recipient,kind,created,serial) VALUES (?,?,?,?,?)",(n,peer,body.kind,int(time.time()),serial)).lastrowid
        c.execute("UPDATE catalog_gifts SET issued=issued+1 WHERE id=?",(item["id"],))
        c.execute("INSERT INTO gift_numbers VALUES (?,?)",(gid,item["issued"]+1))
        c.execute("INSERT INTO gift_details(gift_id,visible,anonymous,message) VALUES (?,?,?,?)",(gid,0,int(body.anonymous),body.message.strip()))
        if body.request_id: c.execute("INSERT INTO gift_orders VALUES (?,?,?)",(n,body.request_id,gid))
        # Gift and its chat receipt commit together; retries return above.
        title=item["name"]
        note=body.message.strip()
        now=int(time.time())
        if n==peer:
            receipts=[(n,n,f"🎁 Вы приобрели подарок «{title}» за {item['price']} ⭐.")]
        elif body.anonymous:
            receipts=[(n,n,f"🎁 Вы отправили анонимный подарок «{title}»."),(peer,peer,f"🎁 Вы получили анонимный подарок «{title}».")]
        else:
            receipts=[(n,peer,f"🎁 Подарок «{title}»")]
        for sender,recipient,text in receipts:
            if note: text+="\n"+note
            mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(sender,recipient,text,now)).lastrowid
            c.execute("INSERT INTO gift_receipts VALUES (?,?,?)",(mid,gid,item["price"]))
        c.commit()
    return {"serial":serial}


def gift_rating(c,n):
    # Count actual paid gifts once, excluding gifts to oneself and admin grants.
    points=c.execute("""SELECT COALESCE(SUM(p.price),0) FROM gifts g JOIN
       (SELECT gift_id,MAX(price) AS price FROM gift_receipts GROUP BY gift_id) p ON p.gift_id=g.id
       WHERE g.sender=? AND COALESCE((SELECT sender FROM gift_transfers tr WHERE tr.gift_id=g.id ORDER BY version LIMIT 1),g.recipient)<>g.sender AND NOT EXISTS(SELECT 1 FROM gift_sales sale WHERE sale.gift_id=g.id)""",(n,)).fetchone()[0]
    return {"points":points,"level":1+points//1000,"next_level_points":(points//1000+1)*1000}

# Internal collectible upgrades. No blockchain minting or external payments.
UPGRADE_BACKDROPS=(
    {"name":"Midnight","id":1,"permille":30,"center":0x5778B1,"edge":0x233A69,"pattern":0xA4BDEB,"text":0xEDF3FF},
    {"name":"Amethyst","id":2,"permille":90,"center":0x976BBF,"edge":0x513375,"pattern":0xD9B8F4,"text":0xF8EEFF},
    {"name":"Emerald","id":3,"permille":80,"center":0x459D87,"edge":0x1B554C,"pattern":0xA6EBD5,"text":0xECFFF8},
    {"name":"Ruby","id":4,"permille":75,"center":0xC04A5D,"edge":0x6A1E2F,"pattern":0xF5B0B8,"text":0xFFF0F3},
    {"name":"Sapphire","id":5,"permille":75,"center":0x4777D9,"edge":0x1E3D7A,"pattern":0xB8D0FF,"text":0xF3F8FF},
    {"name":"Obsidian","id":6,"permille":45,"center":0x404040,"edge":0x121212,"pattern":0xA9A9A9,"text":0xFFFFFF},
    {"name":"Sunset","id":7,"permille":75,"center":0xFF8A5B,"edge":0xA93F2D,"pattern":0xFFD1B5,"text":0xFFF7F0},
    {"name":"Aurora","id":8,"permille":75,"center":0x50BFA5,"edge":0x215B57,"pattern":0xBDF6EC,"text":0xEEFFFB},
    {"name":"Gold","id":9,"permille":40,"center":0xD5AE52,"edge":0x76571B,"pattern":0xF8E6AB,"text":0xFFFBEF},
    {"name":"Neon","id":10,"permille":60,"center":0x7B5CFF,"edge":0x281D75,"pattern":0xD7D0FF,"text":0xF8F7FF},
    {"name":"Crystal","id":11,"permille":60,"center":0x82D7FF,"edge":0x2B7094,"pattern":0xDDF5FF,"text":0xF7FDFF},
    {"name":"Frost","id":12,"permille":60,"center":0xB6D2E7,"edge":0x587187,"pattern":0xEAF6FF,"text":0xFFFFFF},
    {"name":"Lavender","id":13,"permille":65,"center":0xAD8AD8,"edge":0x65488C,"pattern":0xE3C9FF,"text":0xFFF5FF},
    {"name":"Rosewood","id":14,"permille":65,"center":0xAC687E,"edge":0x653247,"pattern":0xF4B8D0,"text":0xFFF0F7},
    {"name":"Turquoise","id":15,"permille":65,"center":0x42AAB7,"edge":0x205C6A,"pattern":0xB0EDF2,"text":0xF0FFFF},
    {"name":"Ivory","id":16,"permille":40,"center":0xC8BB9A,"edge":0x82724E,"pattern":0xFFF0CA,"text":0xFFFFFF},
)
UPGRADE_SYMBOLS=(
    {"name":"Star","id":1,"permille":110},
    {"name":"Diamond","id":2,"permille":110},
    {"name":"Crown","id":3,"permille":80},
    {"name":"Flame","id":4,"permille":70},
    {"name":"Orbit","id":5,"permille":65},
    {"name":"Heart","id":6,"permille":80},
    {"name":"Lightning","id":7,"permille":70},
    {"name":"Crystal Spark","id":8,"permille":65},
    {"name":"Lotus","id":9,"permille":65},
    {"name":"Halo","id":10,"permille":65},
    {"name":"Moon","id":11,"permille":60},
    {"name":"Flower","id":12,"permille":60},
    {"name":"Shield","id":13,"permille":55},
    {"name":"Snowflake","id":14,"permille":45},
)

def symbol_art(item):
    import math
    p=lambda v:{"a":0,"k":v}
    def radial(n,outer,inner=None,angle=0):
        return [[round(256+(outer if inner is None or i%2==0 else inner)*math.sin(angle+2*math.pi*i/n),3),round(256-(outer if inner is None or i%2==0 else inner)*math.cos(angle+2*math.pi*i/n),3)] for i in range(n)]
    def path(v):
        return {"ty":"sh","ks":p({"i":[[0,0]]*len(v),"o":[[0,0]]*len(v),"v":v,"c":True})}
    def ring(rx,ry,w):
        return [{"ty":"el","p":p([256,256]),"s":p([rx*2,ry*2])},{"ty":"st","c":p([1,1,1,1]),"o":p(100),"w":p(w),"lc":2,"lj":2}]
    k=item["id"]
    if k==1:v=radial(10,190,82)
    elif k==2:v=[[256,64],[448,256],[256,448],[64,256]]
    elif k==3:v=[[65,128],[166,225],[256,65],[346,225],[447,128],[400,407],[112,407]]
    elif k==4:v=[[255,45],[330,150],[350,220],[390,179],[430,310],[385,415],[256,466],[128,405],[83,315],[147,172],[165,267],[212,195]]
    elif k==6:v=[[round(256+10*16*math.sin(t)**3,3),round(240-10*(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t)),3)] for t in [i*2*math.pi/64 for i in range(64)]]
    elif k==7:v=[[270,40],[105,278],[222,278],[175,472],[418,201],[292,201]]
    elif k==8:v=radial(8,210,55)
    elif k==9:v=radial(16,185,115)
    elif k==11:v=[[round(256+165*math.cos(t),3),round(256+165*math.sin(t),3)] for t in [(-math.pi/2+i*math.pi*1.6/40) for i in range(41)]]+[[320,315],[292,220],[325,125]]
    elif k==12:v=radial(12,180,105)
    elif k==13:v=[[256,55],[420,115],[409,295],[360,378],[256,463],[152,378],[103,295],[92,115]]
    elif k==14:v=radial(24,205,75)
    else:v=[]
    if k==5:shapes=ring(200,95,35)+[path(radial(24,64)),{"ty":"fl","c":p([1,1,1,1]),"o":p(100),"r":2}]
    elif k==10:shapes=ring(180,180,45)
    else:shapes=[path(v),{"ty":"fl","c":p([1,1,1,1]),"o":p(100),"r":2 if k>2 else 1}]
    data={"v":"5.7.4","fr":30,"ip":0,"op":30,"w":512,"h":512,"nm":item["name"],"ddd":0,"assets":[],"layers":[{"ddd":0,"ind":1,"ty":4,"nm":"Symbol","sr":1,"ks":{"o":p(100),"r":p(0),"p":p([0,0,0]),"a":p([0,0,0]),"s":p([100,100,100])},"ao":0,"shapes":shapes,"ip":0,"op":30,"st":0,"bm":0}]}
    raw=gzip.compress(json.dumps(data,separators=(",",":")).encode(),mtime=0)
    return hashlib.sha256(raw).hexdigest(),raw

NON_UPGRADABLE_GIFTS={"tecno-charger","ai-hoshino"}
UPGRADE_MODEL_KINDS={"plush-pepe","durovs-cap","heart-locket","precious-peach","astral-shard","toy-bear","diamond-ring","kissed-frog","desk-calendar","santa-hat","lol-pop","jelly-bunny","sakura-flower","swiss-watch","loot-bag","eternal-rose","jester-hat"}

def seed_family_attributes(c):
    manifest=Path(__file__).with_name("jester_hat_attributes.json")
    if not manifest.exists():return
    data=json.loads(manifest.read_text())
    for category,expected in (("backdrops",60),("symbols",146)):
        items=data[category]
        if len(items)!=expected or sum(x["permille"] for x in items)!=1000:
            raise ValueError("Invalid Jester Hat attribute pool")
        for raw_item in items:
            item=dict(raw_item)
            asset=""
            if category=="symbols":
                raw=base64.b64decode(item.pop("tgs"),validate=True)
                asset=hashlib.sha256(raw).hexdigest()
                item["asset"]=asset
                c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,raw))
            c.execute("INSERT INTO upgrade_family_attributes(kind,category,attribute_id,data,asset) VALUES (?,?,?,?,?) ON CONFLICT(kind,category,attribute_id) DO UPDATE SET data=excluded.data,asset=excluded.asset",("jester-hat",category,item["id"],json.dumps(item,ensure_ascii=False),asset))

def seed_upgrade_art(c):
    c.execute("UPDATE catalog_gifts SET upgrade_enabled=0 WHERE kind IN ('tecno-charger','ai-hoshino')")
    c.execute("BEGIN IMMEDIATE")
    seed_family_attributes(c)
    c.commit()
    manifest=Path(__file__).with_name("upgrade_models.json")
    if manifest.exists():
        data=json.loads(manifest.read_text())
        c.execute("BEGIN IMMEDIATE")
        for kind,models in data.items():
            if kind not in UPGRADE_MODEL_KINDS or sum(x["permille"] for x in models)!=1000:
                raise ValueError("Invalid collectible model weights")
            c.execute("UPDATE upgrade_model_catalog SET active=0 WHERE kind=?",(kind,))
            for model in models:
                raw=base64.b64decode(model["tgs"],validate=True)
                asset=hashlib.sha256(raw).hexdigest()
                c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,raw))
                c.execute("INSERT INTO upgrade_model_catalog(kind,asset,name,permille) VALUES (?,?,?,?) ON CONFLICT(kind,asset) DO UPDATE SET name=excluded.name,permille=excluded.permille,active=1",(kind,asset,model["name"],model["permille"]))
            applied=c.execute("INSERT OR IGNORE INTO catalog_migrations VALUES (?)",("collectible-models-v1:"+kind,)).rowcount
            if applied:
                if kind=="jester-hat":
                    # Preserve administrator-defined finite supply; only convert the formerly unlimited gift.
                    c.execute("UPDATE catalog_gifts SET supply=MAX(100000,issued),upgrade_enabled=1 WHERE kind=? AND supply=0",(kind,))
                c.execute("UPDATE catalog_gifts SET upgrade_enabled=1 WHERE kind=? AND supply>0",(kind,))
        c.commit()
    for item in UPGRADE_SYMBOLS:
        asset,raw=symbol_art(item)
        c.execute("INSERT OR IGNORE INTO gift_art VALUES (?,?)",(asset,raw))

def upgrade_symbols():
    return [dict(item,asset=symbol_art(item)[0]) for item in UPGRADE_SYMBOLS]

def upgrade_price(row):
    return max(1,(int(row["price"])+1)//2)

def upgrade_choice(items):
    total=sum(item["permille"] for item in items)
    if total<=0:raise RuntimeError("Invalid upgrade weights")
    draw=secrets.randbelow(total)
    for item in items:
        draw-=item["permille"]
        if draw<0:return dict(item)
    raise RuntimeError("Invalid upgrade weights")

def diverse_upgrade(c,owner,kind,spec):
    # Prefer fresh attributes for the same owner and gift family, but do not
    # promise globally unique combinations or mutate previously issued gifts.
    recent=[json.loads(row[0]) for row in c.execute(
        "SELECT u.attributes FROM gift_upgrades u JOIN gifts g ON g.id=u.gift_id WHERE g.recipient=? AND u.kind=? ORDER BY u.num DESC LIMIT 8",(owner,kind))]
    def key(attr,field):
        return attr.get(field,{}).get("id" if field=="backdrop" else "asset")
    combo={}
    for field,pool in (("model",spec["models"]),("backdrop",spec["backdrops"]),("symbol",spec["symbols"])):
        # Relax the oldest exclusion first if a particular family has few variants.
        for window in range(min(3,len(recent)),-1,-1):
            excluded={key(old,field) for old in recent[:window]}
            eligible=[x for x in pool if x["permille"]>0 and x.get("id" if field=="backdrop" else "asset") not in excluded]
            if eligible:
                combo[field]=upgrade_choice(eligible)
                break
        if field not in combo:raise RuntimeError("No available collectible attribute")
    return combo

def upgrade_spec(c,row):
    models=[dict(x) for x in c.execute("SELECT name,asset,permille,id+100000 AS document_index FROM upgrade_model_catalog WHERE kind=? AND active=1 ORDER BY id",(row["kind"],))]
    if not models or sum(x["permille"] for x in models)!=1000:raise HTTPException(503,"COLLECTIBLE_MODELS_UNAVAILABLE")
    if row["kind"]=="jester-hat":
        pools={category:[json.loads(x[0]) for x in c.execute("SELECT data FROM upgrade_family_attributes WHERE kind=? AND category=? ORDER BY attribute_id",(row["kind"],category))] for category in ("backdrops","symbols")}
        if any(not items or sum(x["permille"] for x in items)!=1000 for items in pools.values()):
            raise HTTPException(503,"JESTER_ATTRIBUTES_UNAVAILABLE")
        return {"price":upgrade_price(row),"models":models,"model":models[0],**pools}
    return {"price":upgrade_price(row),"models":models,"model":models[0],"backdrops":UPGRADE_BACKDROPS,"symbols":upgrade_symbols()}

def upgrade_definition(c,kind):
    row=c.execute("SELECT * FROM catalog_gifts WHERE kind=?",(kind,)).fetchone()
    if kind in NON_UPGRADABLE_GIFTS or not row or not row["upgrade_enabled"] or row["supply"]<=0 or not row["asset"]:
        raise HTTPException(400,"GIFT_UPGRADE_UNAVAILABLE")
    return row

def collectible_gift(c,gid):
    row=c.execute("SELECT attributes FROM gift_upgrades WHERE gift_id=?",(gid,)).fetchone()
    return json.loads(row["attributes"]) if row else None

@app.get("/v1/gifts/upgrade-preview/{kind}")
def gift_upgrade_preview(kind:str,request:Request):
    session(request)
    with db() as c:
        return upgrade_spec(c,upgrade_definition(c,kind))

class GiftUpgrade(BaseModel):
    expected_price:int=Field(gt=0,strict=True)
    keep_original_details:bool=False

def upgrade_owned(c,gid,n):
    row=c.execute("SELECT g.* FROM gifts g WHERE g.id=? AND g.recipient=? AND NOT EXISTS(SELECT 1 FROM gift_sales s WHERE s.gift_id=g.id)",(gid,n)).fetchone()
    if not row:raise HTTPException(404,"Gift not found")
    return row

@app.get("/v1/gifts/{gid}/upgrade")
def gift_upgrade_quote(gid:int,request:Request):
    _,n=session(request)
    with db() as c:
        row=upgrade_owned(c,gid,n)
        prior=collectible_gift(c,gid)
        if prior:return {"collectible":prior,"price":0}
        return upgrade_spec(c,upgrade_definition(c,row["kind"]))

@app.post("/v1/gifts/{gid}/upgrade")
def gift_upgrade(gid:int,body:GiftUpgrade,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        row=upgrade_owned(c,gid,n)
        prior=collectible_gift(c,gid)
        if prior:return {"collectible":prior,"balance":money_state(c,n)["stars"]}
        definition=upgrade_definition(c,row["kind"])
        spec=upgrade_spec(c,definition)
        if body.expected_price!=spec["price"]:raise HTTPException(412,"GIFT_UPGRADE_PRICE_CHANGED")
        number=c.execute("SELECT COALESCE(MAX(num),0)+1 FROM gift_upgrades WHERE kind=?",(row["kind"],)).fetchone()[0]
        data={"id":gid,"kind":row["kind"],"title":definition["name"],"num":number,"slug":row["kind"]+"-"+str(number),**diverse_upgrade(c,n,row["kind"],spec),"price":spec["price"],"created":int(time.time()),"supply":definition["supply"],"keep_original_details":body.keep_original_details}
        money_change(c,n,0,-spec["price"],"gift_upgrade",str(gid))
        c.execute("INSERT INTO gift_upgrades(gift_id,kind,num,attributes) VALUES (?,?,?,?)",(gid,row["kind"],number,json.dumps(data,ensure_ascii=False)))
        if not body.keep_original_details:
            c.execute("UPDATE gift_details SET anonymous=1,message='' WHERE gift_id=?",(gid,))
        c.commit()
        return {"collectible":data,"balance":money_state(c,n)["stars"]}

@app.post("/v1/gifts/{gid}/sell")
def sell_gift(gid:int,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        if collectible_gift(c,gid):raise HTTPException(400,"COLLECTIBLE_NOT_CONVERTIBLE")
        prior=c.execute("SELECT owner,proceeds FROM gift_sales WHERE gift_id=?",(gid,)).fetchone()
        if prior:
            if prior["owner"]!=n:raise HTTPException(404,"Gift not found")
            return {"ok":True,"proceeds":prior["proceeds"]}
        row=c.execute("SELECT g.sender,MAX(r.price) AS price FROM gifts g JOIN gift_receipts r ON r.gift_id=g.id WHERE g.id=? AND g.recipient=? GROUP BY g.id",(gid,n)).fetchone()
        if not row or row["price"]<2:raise HTTPException(404,"Gift not convertible")
        proceeds=row["price"]//2
        money_change(c,n,0,proceeds,"gift_sale")
        c.execute("INSERT INTO gift_sales VALUES (?,?,?,?,?,?)",(gid,n,row["sender"],row["price"],proceeds,int(time.time())))
        c.execute("UPDATE gift_details SET visible=0 WHERE gift_id=?",(gid,))
        c.commit()
        return {"ok":True,"proceeds":proceeds}

class StoryCreate(BaseModel):
    text:str=Field(min_length=1,max_length=280)

def story_quota(c,n,now):
    premium=premium_status(c,n)["active"]
    used=c.execute("SELECT COUNT(*) FROM story_publications WHERE owner=? AND created>?",(n,now-604800)).fetchone()[0]
    next_slot=c.execute("SELECT created FROM story_publications WHERE owner=? AND created>? ORDER BY created DESC LIMIT 1 OFFSET 99",(n,now-604800)).fetchone()
    return {"premium":premium,"used":used,"limit":None if premium else 100,"remaining":None if premium else max(0,100-used),"retry_at":next_slot[0]+604800 if next_slot and not premium else 0}

def story_check(c,n,now):
    money_active(c,n)
    quota=story_quota(c,n,now)
    if quota["remaining"]==0:raise HTTPException(429,"STORY_SEND_FLOOD_WEEKLY_"+str(quota["retry_at"]))

def story_visible(c,n,owner,audience):
    if owner==n:return True
    if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,owner,owner,n)).fetchone():return False
    if audience=="public":return True
    return bool(c.execute("SELECT 1 FROM messages WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?) LIMIT 1",(n,owner,owner,n)).fetchone())

def story_cleanup(c,now):
    c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM story_assets WHERE expires<=?)",(now,))
    c.execute("DELETE FROM stories WHERE id IN (SELECT story_id FROM story_assets WHERE expires<=?) OR (created<=? AND NOT EXISTS(SELECT 1 FROM story_assets WHERE story_id=stories.id))",(now,now-86400))
    c.execute("DELETE FROM story_assets WHERE expires<=?",(now,))
    c.execute("DELETE FROM story_publications WHERE created<=?",(now-604800,))

@app.get("/v1/stories/quota")
def stories_quota(request:Request):
    _,n=session(request)
    with db() as c:return story_quota(c,n,int(time.time()))

@app.get("/v1/stories")
def get_stories(request:Request,owner:str="",before:int=0):
    _,n=session(request)
    if owner:owner=normalize_number(owner)
    with db() as c:
        now=int(time.time())
        rows=c.execute("""SELECT s.*,COALESCE(p.name,s.owner) AS name,COALESCE(a.audience,'contacts') AS audience,
          COALESCE(a.expires,s.created+86400) AS expires,a.media_id,a.kind,a.width,a.height,a.duration,m.name AS file_name,m.mime,m.size,
          COALESCE(r.max_id,0) AS max_read_id
          FROM stories s LEFT JOIN profiles p ON p.number=s.owner LEFT JOIN story_assets a ON a.story_id=s.id
          LEFT JOIN media m ON m.id=a.media_id LEFT JOIN story_reads r ON r.owner=s.owner AND r.viewer=?
          WHERE COALESCE(a.expires,s.created+86400)>? AND (?='' OR s.owner=?) AND (?=0 OR s.id<?)
          AND (s.owner=? OR ((a.audience='public' OR EXISTS(SELECT 1 FROM messages m WHERE (m.sender=s.owner AND m.recipient=?) OR (m.sender=? AND m.recipient=s.owner)))
          AND NOT EXISTS(SELECT 1 FROM blocks b WHERE (b.owner=? AND b.peer=s.owner) OR (b.owner=s.owner AND b.peer=?))))
          ORDER BY s.id DESC LIMIT 100""",(n,now,owner,owner,before,before,n,n,n,n,n)).fetchall()
        items=[]
        for row in rows:
            item=dict(row)
            if item["media_id"]:item["attachment"]={"id":item["media_id"],"kind":item["kind"],"name":item["file_name"],"mime":item["mime"],"size":item["size"],"width":item["width"],"height":item["height"],"duration":item["duration"]}
            items.append(item)
    return {"stories":items,"users":[public_profile(p) for p in sorted({x["owner"] for x in items})]}

@app.post("/v1/stories")
def new_story(body:StoryCreate,request:Request):
    _,n=session(request)
    if not allow("story:"+n,60):raise HTTPException(429,"Too many requests")
    value=body.text.strip()
    if not value:raise HTTPException(400,"Empty story")
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        story_cleanup(c,now);story_check(c,n,now)
        mid=c.execute("INSERT INTO stories(owner,text,created) VALUES (?,?,?)",(n,value,now)).lastrowid
        c.execute("INSERT INTO story_publications VALUES (?,?,?)",(mid,n,now));c.commit()
        return {"id":mid}

@app.post("/v1/stories/media")
async def publish_story_media(request:Request,caption:str="",kind:str="photo",audience:str="contacts",width:int=0,height:int=0,duration:int=0,period:int=86400,request_id:str=""):
    _,n=session(request)
    if not allow("story:"+n,60):raise HTTPException(429,"Too many requests")
    if len(caption)>2048 or kind not in ("photo","video") or audience not in ("public","contacts") or period not in (21600,43200,86400,172800) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",request_id) or not 0<=width<=8192 or not 0<=height<=8192 or not 0<=duration<=60:raise HTTPException(400,"Invalid story")
    raw=await read_limited(request,MAX_MEDIA)
    mime=file_mime(raw,"")
    if kind=="photo" and mime not in ("image/jpeg","image/png","image/webp") or kind=="video" and mime!="video/mp4":raise HTTPException(400,"Invalid media")
    sig=hashlib.sha256(raw+json.dumps([caption,kind,audience,width,height,duration,period]).encode()).hexdigest()
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        prior=c.execute("SELECT signature,story_id FROM story_orders WHERE owner=? AND request_id=?",(n,request_id)).fetchone()
        if prior:
            if prior["signature"]!=sig:raise HTTPException(409,"Order mismatch")
            existing=c.execute("SELECT s.id,s.created,a.expires,a.media_id,m.name,m.mime,m.size,a.kind,a.width,a.height,a.duration FROM stories s JOIN story_assets a ON a.story_id=s.id JOIN media m ON m.id=a.media_id WHERE s.id=?",(prior["story_id"],)).fetchone()
            if not existing:raise HTTPException(410,"Story expired")
            result=dict(existing)
        else:
            story_cleanup(c,now);story_check(c,n,now)
            if not premium_status(c,n)["active"] and (period!=86400 or len(caption)>200):raise HTTPException(403,"PREMIUM_REQUIRED")
            aid=store_media(c,n,"story.mp4" if kind=="video" else "story.jpg",mime,raw)
            mid=c.execute("INSERT INTO stories(owner,text,created) VALUES (?,?,?)",(n,caption,now)).lastrowid
            c.execute("INSERT INTO story_publications VALUES (?,?,?)",(mid,n,now))
            c.execute("INSERT INTO story_assets VALUES (?,?,?,?,?,?,?,?)",(mid,aid,kind,width,height,duration,audience,now+period))
            c.execute("INSERT INTO story_orders VALUES (?,?,?,?)",(n,request_id,sig,mid))
            result={"id":mid,"created":now,"expires":now+period,"media_id":aid,"name":"story.mp4" if kind=="video" else "story.jpg","mime":mime,"size":len(raw),"kind":kind,"width":width,"height":height,"duration":duration}
        c.commit()
    result["owner"]=n;result["text"]=caption;result["audience"]=audience
    result["attachment"]={**{k:result[k] for k in ("name","mime","size","kind","width","height","duration")},"id":result["media_id"]}
    return result

class StoryRead(BaseModel):
    owner:str
    max_id:int=Field(ge=0)

@app.post("/v1/stories/read")
def read_story(body:StoryRead,request:Request):
    _,n=session(request);owner=normalize_number(body.owner)
    with db() as c:
        row=c.execute("SELECT s.owner,COALESCE(a.audience,'contacts') AS audience FROM stories s LEFT JOIN story_assets a ON a.story_id=s.id WHERE s.id=? AND s.owner=? AND COALESCE(a.expires,s.created+86400)>?",(body.max_id,owner,int(time.time()))).fetchone()
        if not row or not story_visible(c,n,owner,row["audience"]):raise HTTPException(404,"Story not found")
        c.execute("INSERT INTO story_reads VALUES (?,?,?) ON CONFLICT(viewer,owner) DO UPDATE SET max_id=MAX(max_id,excluded.max_id)",(n,owner,body.max_id))
    return {"ok":True}

@app.delete("/v1/stories/{mid}")
def delete_story(mid:int,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("DELETE FROM stories WHERE id=? AND owner=?",(mid,n)).rowcount:raise HTTPException(404,"Story not found")
        c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM story_assets WHERE story_id=?)",(mid,))
        c.execute("DELETE FROM story_assets WHERE story_id=?",(mid,))
        c.commit()
    return {"ok":True}

# Independent Powergram Bot API. Tokens are never stored in plaintext.
class BotCreate(BaseModel):
    name: str = Field(min_length=1,max_length=64)
    username: str = Field(min_length=5,max_length=32)

@app.post("/v1/bots")
def create_bot(body:BotCreate,request:Request):
    _,owner=session(request)
    if not allow("bot-create:"+owner,5): raise HTTPException(429,"Too many requests")
    return create_owned_bot(owner,body.name,body.username)

def create_owned_bot(owner,name,username):
    username=username.strip().lstrip("@").lower()
    name=name.strip()
    if not 1<=len(name)<=64 or not re.fullmatch(r"[a-z0-9_]{5,32}",username) or not username.endswith("bot"):
        raise HTTPException(400,"Username must end in bot")
    token=secrets.token_urlsafe(48)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM bots WHERE owner=?",(owner,)).fetchone()[0]>=20:
            raise HTTPException(429,"Bot limit")
        if c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE",(username,)).fetchone():
            raise HTTPException(409,"Username taken")
        while True:
            d=f"{secrets.randbelow(100000000):08d}"
            n=f"TG-{d[:4]}-{d[4:]}"
            if not c.execute("SELECT 1 FROM accounts WHERE number=? UNION SELECT 1 FROM bots WHERE number=?",(n,n)).fetchone(): break
        c.execute("INSERT INTO bots(number,owner,token_hash) VALUES (?,?,?)",(n,owner,digest("bot:"+token)))
        c.execute("INSERT INTO profiles(number,name) VALUES (?,?)",(n,name))
        c.execute("INSERT INTO profile_details(number,username) VALUES (?,?)",(n,username))
        c.commit()
    return {"id":n,"username":username,"token":token}

@app.get("/v1/bots")
def list_bots(request:Request):
    _,owner=session(request)
    with db() as c:
        return {"bots":[dict(x) for x in c.execute("SELECT b.number AS id,b.active,p.name,d.username FROM bots b JOIN profiles p ON p.number=b.number JOIN profile_details d ON d.number=b.number WHERE b.owner=?",(owner,))]}

@app.post("/v1/bots/{number}/token")
def rotate_bot_token(number:str,request:Request):
    _,owner=session(request)
    token=secrets.token_urlsafe(48)
    with db() as c:
        if not c.execute("UPDATE bots SET token_hash=? WHERE number=? AND owner=? AND active=1",(digest("bot:"+token),number,owner)).rowcount:
            raise HTTPException(404,"Bot not found")
    return {"token":token}

def bot_identity(c,n):
    row=c.execute("SELECT p.name,d.username FROM profiles p LEFT JOIN profile_details d ON d.number=p.number WHERE p.number=?",(n,)).fetchone()
    return {"id":n,"is_bot":bool(c.execute("SELECT 1 FROM bots WHERE number=?",(n,)).fetchone()),"first_name":row["name"] if row else n,"username":row["username"] if row else None}

@app.api_route("/bot/{method}",methods=["GET","POST"])
async def bot_api(method:str,request:Request):
    from fastapi.responses import JSONResponse
    def fail(code,msg):
        return JSONResponse({"ok":False,"error_code":code,"description":msg},status_code=code)
    scheme,_,token=request.headers.get("Authorization","").partition(" ")
    if scheme.lower()!="bearer" or not re.fullmatch(r"[A-Za-z0-9_-]{64}",token):
        return fail(401,"Unauthorized")
    with db() as c:
        row=c.execute("SELECT number FROM bots WHERE token_hash=? AND active=1 AND NOT EXISTS(SELECT 1 FROM account_freezes WHERE number=bots.owner OR number=bots.number)",(digest("bot:"+token),)).fetchone()
    if not row: return fail(401,"Unauthorized")
    n=row["number"]
    if not allow("bot-api:"+n,120): return fail(429,"Too many requests")
    try:
        data=dict(request.query_params)
        if request.method=="POST":
            raw=bytearray()
            async for chunk in request.stream():
                if len(raw)+len(chunk)>MAX_MEDIA*2: return fail(413,"Request too large")
                raw.extend(chunk)
            if raw:
                payload=json.loads(raw)
                if not isinstance(payload,dict): return fail(400,"Invalid JSON object")
                data.update(payload)
        with db() as c:
            if method=="getMe":
                result=bot_identity(c,n)
            elif method=="getChatMenuButton":
                saved=c.execute("SELECT menu FROM bot_menu WHERE number=?",(n,)).fetchone()
                result=json.loads(saved["menu"]) if saved else {"type":"default"}
            elif method=="setChatMenuButton":
                if request.method!="POST": return fail(405,"POST required")
                menu=data.get("menu_button",{"type":"default"})
                if not isinstance(menu,dict) or menu.get("type") not in ("default","commands","web_app"): return fail(400,"Invalid menu")
                if menu["type"]=="web_app":
                    validate_bot_markup({"inline_keyboard":[[{"text":menu.get("text"),"web_app":menu.get("web_app")}]]})
                c.execute("INSERT INTO bot_menu VALUES (?,?) ON CONFLICT(number) DO UPDATE SET menu=excluded.menu",(n,json.dumps(menu)))
                result=True
            elif method=="answerCallbackQuery":
                if request.method!="POST": return fail(405,"POST required")
                event=c.execute("SELECT payload FROM bot_events WHERE id=? AND bot=?",(int(data.get("callback_query_id",0)),n)).fetchone()
                if not event or "callback_query" not in json.loads(event["payload"]): return fail(404,"Callback not found")
                result=True
            elif method=="sendInvoice":
                if request.method!="POST": return fail(405,"POST required")
                peer=normalize_number(str(data.get("chat_id","")))
                title=data.get("title")
                payload=data.get("payload")
                prices=data.get("prices")
                if data.get("currency")!="XTR" or not isinstance(title,str) or not 1<=len(title)<=64 or not isinstance(payload,str) or not 1<=len(payload)<=128 or not isinstance(prices,list) or len(prices)!=1 or not isinstance(prices[0],dict): return fail(400,"Invalid invoice")
                amount=prices[0].get("amount")
                if type(amount)!=int or not 1<=amount<=1000000: return fail(400,"Invalid amount")
                c.execute("BEGIN IMMEDIATE")
                bot_peer_check(c,n,peer)
                owner=c.execute("SELECT owner FROM bots WHERE number=?",(n,)).fetchone()["owner"]
                if not owner or owner==peer: return fail(400,"Invalid payer")
                now=int(time.time())
                mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(n,peer,title+" — "+str(amount)+" ⭐",now)).lastrowid
                c.execute("INSERT INTO bot_invoices(message_id,bot,payer,owner,amount,title,payload) VALUES (?,?,?,?,?,?,?)",(mid,n,peer,owner,amount,title,payload))
                c.commit()
                result={"message_id":mid,"chat":{"id":peer,"type":"private"},"date":now,"invoice":{"title":title,"total_amount":amount,"currency":"XTR"}}
            elif method=="getMyCommands":
                saved=c.execute("SELECT commands FROM bot_commands WHERE number=?",(n,)).fetchone()
                result=json.loads(saved["commands"]) if saved else []
            elif method in ("setMyCommands","deleteMyCommands"):
                if request.method!="POST": return fail(405,"POST required")
                commands=data.get("commands",[]) if method=="setMyCommands" else []
                if not isinstance(commands,list) or len(commands)>100: return fail(400,"Invalid commands")
                seen=set()
                for item in commands:
                    if not isinstance(item,dict) or not isinstance(item.get("command"),str) or not re.fullmatch(r"[a-z0-9_]{1,32}",item["command"]) or not isinstance(item.get("description"),str) or not 1<=len(item["description"])<=256 or item["command"] in seen: return fail(400,"Invalid command")
                    seen.add(item["command"])
                c.execute("INSERT INTO bot_commands VALUES (?,?) ON CONFLICT(number) DO UPDATE SET commands=excluded.commands",(n,json.dumps(commands,ensure_ascii=False)))
                result=True
            elif method in ("sendPhoto","sendVideo","sendDocument","sendVoice"):
                if request.method!="POST": return fail(405,"POST required")
                peer=normalize_number(str(data.get("chat_id","")))
                require_peer(c,peer)
                if not c.execute("SELECT 1 FROM messages WHERE sender=? AND recipient=?",(peer,n)).fetchone(): return fail(403,"User must contact bot first")
                encoded=data.get("file_base64")
                if not isinstance(encoded,str) or len(encoded)>MAX_MEDIA*2: return fail(400,"Invalid file")
                raw=base64.b64decode(encoded,validate=True)
                if not raw or len(raw)>MAX_MEDIA: return fail(413,"Invalid file size")
                kind={"sendPhoto":"photo","sendVideo":"video","sendDocument":"file","sendVoice":"voice"}[method]
                name=str(data.get("filename","file"))[:120].replace("/","_").replace(chr(92),"_")
                caption=data.get("caption","")
                if not isinstance(caption,str) or len(caption)>1024: return fail(400,"Invalid caption")
                saved=put_attachment(n,peer,name,str(data.get("mime","")),raw,kind,caption=caption)
                result={"message_id":saved["id"],"chat":{"id":peer,"type":"private"},"date":saved["created"],"file_id":saved["attachment"],"caption":caption}
            elif method=="getUpdates":
                offset=max(0,int(data.get("offset",0)))
                limit=max(1,min(100,int(data.get("limit",100))))
                rows=c.execute("SELECT * FROM messages WHERE recipient=? AND id>=? AND NOT EXISTS(SELECT 1 FROM bot_events WHERE id=messages.id) ORDER BY id LIMIT ?",(n,offset,limit)).fetchall()
                result=[{"update_id":x["id"],"message":{"message_id":x["id"],"from":bot_identity(c,x["sender"]),"chat":{"id":x["sender"],"type":"private"},"date":x["created"],"text":x["body"]}} for x in rows]
                events=c.execute("SELECT id,payload FROM bot_events WHERE bot=? AND id>=? ORDER BY id LIMIT ?",(n,offset,limit)).fetchall()
                result.extend({"update_id":x["id"],**json.loads(x["payload"])} for x in events)
                result=sorted(result,key=lambda x:x["update_id"])[:limit]
            elif method in ("sendMessage","editMessageText","deleteMessage","editMessageReplyMarkup"):
                if request.method!="POST": return fail(405,"POST required")
                peer=normalize_number(str(data.get("chat_id","")))
                c.execute("BEGIN IMMEDIATE")
                require_peer(c,peer)
                if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone():
                    return fail(403,"Messaging unavailable")
                if not c.execute("SELECT 1 FROM messages WHERE sender=? AND recipient=?",(peer,n)).fetchone():
                    return fail(403,"User must contact bot first")
                if method in ("sendMessage","editMessageText"):
                    value=data.get("text")
                    if not isinstance(value,str) or not 1<=len(value.strip())<=4000: return fail(400,"Invalid text")
                    value=value.strip()
                if method=="sendMessage":
                    now=int(time.time())
                    mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(n,peer,value,now)).lastrowid
                else:
                    mid=int(data.get("message_id",0))
                    old=c.execute("SELECT * FROM messages WHERE id=? AND sender=? AND recipient=?",(mid,n,peer)).fetchone()
                    if not old: return fail(404,"Message not found")
                    now=old["created"]
                    if method=="deleteMessage":
                        c.execute("INSERT INTO message_tombstones(message_id,sender,recipient,deleted) VALUES (?,?,?,?)",(mid,old["sender"],old["recipient"],int(time.time())))
                        c.execute("DELETE FROM attachment_details WHERE media_id IN (SELECT media_id FROM message_media WHERE message_id=?)",(mid,))
                        c.execute("DELETE FROM media WHERE id IN (SELECT media_id FROM message_media WHERE message_id=?)",(mid,))
                        c.execute("DELETE FROM message_media WHERE message_id=?",(mid,))
                        c.execute("DELETE FROM messages WHERE id=?",(mid,))
                        c.execute("DELETE FROM message_edits WHERE message_id=?",(mid,))
                        c.execute("DELETE FROM reactions WHERE message_id=?",(mid,))
                        c.execute("DELETE FROM hidden_messages WHERE message_id=?",(mid,))
                    elif method=="editMessageText":
                        if c.execute("SELECT 1 FROM message_media WHERE message_id=?",(mid,)).fetchone(): return fail(400,"Cannot edit attachment text")
                        c.execute("UPDATE messages SET body=? WHERE id=?",(value,mid))
                        c.execute("INSERT INTO message_edits VALUES (?,?) ON CONFLICT(message_id) DO UPDATE SET edited=excluded.edited",(mid,int(time.time())))
                if method=="deleteMessage":
                    c.execute("DELETE FROM bot_markup WHERE message_id=?",(mid,))
                elif "reply_markup" in data or method=="editMessageReplyMarkup":
                    markup=validate_bot_markup(data.get("reply_markup"))
                    if markup is None: c.execute("DELETE FROM bot_markup WHERE message_id=?",(mid,))
                    else: c.execute("INSERT INTO bot_markup VALUES (?,?) ON CONFLICT(message_id) DO UPDATE SET markup=excluded.markup",(mid,json.dumps(markup,ensure_ascii=False)))
                result=True if method in ("deleteMessage","editMessageReplyMarkup") else {"message_id":mid,"from":bot_identity(c,n),"chat":{"id":peer,"type":"private"},"date":now,"text":value}
                c.commit()
            else: return fail(404,"Unknown method")
        return {"ok":True,"result":result}
    except HTTPException as exc: return fail(exc.status_code,str(exc.detail))
    except (ValueError,TypeError,OverflowError,binascii.Error): return fail(400,"Invalid parameters")


# Built-in bot manager. No external Telegram account or bot token required.

def ensure_botfather_avatar(c,n):
    # User-supplied BotFather portrait, resized for profile display.
    raw=base64.b64decode("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABELDA8MChEPDg8TEhEUGSobGRcXGTMkJh4qPDU/Pjs1OjlDS2BRQ0daSDk6U3FUWmNma2xrQFB2fnRofWBpa2f/2wBDARITExkWGTEbGzFnRTpFZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2f/wAARCACgAKADASIAAhEBAxEB/8QAGwAAAgMBAQEAAAAAAAAAAAAABAUAAwYCBwH/xABBEAACAQMCAwcBBQYEAwkAAAABAgMABBEFIRIxQQYTIlFhcYEyQpGhscEUFSMzUtFicoLhNEPwBxYkJUSSk8Li/8QAGgEAAwEBAQEAAAAAAAAAAAAAAAEDAgQFBv/EACgRAAICAgEEAQMFAQAAAAAAAAABAhEDITEEEhNBIjIzUQUjYXGxgf/aAAwDAQACEQMRAD8A3lSpUoAlSpUoAlSpUoAlJtV7TWenSNCuZ512KIdl9z09udcdr9UfTdIxC/BPO3doQd1HMkfH5159xKjx5YFDvsfXf5oGjXf96rydsRrFHnkApb8Sah7Ragm/Gjdd4/7GkdmuJe6zvwsSemx2OaYi2lnXMMfEpOQxbhB36Vm6Go2N7DtbG8gjvYxFnbvEOVHuDuPfetECGAIIIO4IrznUIHtoy81u645EYZSem45c+tfdL1i+0nhVHJTmYX3X/wDPxTTsTVHo1SgdJ1WDVbbvIsq67PGean+3rR1MRKlSpQBKlSpQBKlSpQBKlSpQBKlSpQBKlfM1xcy9xbSy4zwIWx54GaAPNu0V7JrGvPwNlEcxRDoADgn5OT91X21jBEOHgVz1ZgCTQlhbtDdK7nPGhIPrz/WmSHFRyN3RfGlVkhtLf9sX+BFgEnAHp1FPYtuVJrdgbsY4eZ5c/p60Vcapb2AjFy5QvkLtnOKluyuqGros0ZR0V1YYIPWsxf2S2twYST3ZHFHnJx5r646elNodatJNo7iM56E4qi8YT347wbLFxDpvnB/KqReycloH0eeXTboTRjIIKsp6itVa63bzYEmYmPnuPvrKu6qDwAYHlv8AjVlu/HCGHLJx99dmGKnaZwdROWNKSNuCCAQcg+VfaytlqE9mw4DxJ1Q8v9q0lrcLdW6ypkBuh6UZMTgPFmjk/suqVKlSLEqVKlAEqVKlAEoa/vUsoONt2Oyr5mrppUgiaSQ4VRkmsneXT3lw0r7dFHkPKrYsfe98HPnzeNUuQzTZ5bvWUkkYk4JPkBjlTjVJRFp8xP2lKgeZO1J9LUwzQgfzJyD7IN8/OPuFEdo5/wCVCD5ufyH61ScVLIl6I45uGJy9mIjmwsKts6SKMb5PNTVb6rcXDFLG0dzy4mGfwom9UC4cEbxSCVT6N/Y1o7HWVtLRIobSNZFGGY9TXHNJSaZ6MG3BOPsVaTBM3ci94knYkEDw42OOVMJtDtdSaOKWNnfJxlzt5/lVct29zqcM0mOIyDOBgeVM504ZAdxnqDjBqPuy/qhcewNtniXCkb47w0LqUbQotxbqOOMEFTyKnn+lN5AojJZmI/zHeh9RtmXTG3wzrkgfgKbf4MqPpgtnNGbaFJU4muyyg/04XNREWNFRBhVGAKF0wd7ZW0xYA2ruCDzJZcDHzRddvRr6med+oP6UdxRtLKka/UxAFahBDpliAzYRBzPMmlmi2nDC144BIB7sE4HvQV9eGdFi7wyYYsz8gx9B5CrTXkl2rhHPjfhh3Pl8GhtL6C8BMTbjmpGCKJrHW1w9rOssZ3Xp5jyrXo3GitgjIzg9Kjlx9j1wdODN5Fvk6qVKlROglSpXEsgiieRvpUEmgBJ2hvOKRbZDsvif36Cl1pErF5ZRmKIZYf1HovzVMsrTSvI31Ocmn2k20aaak02AOMynPLbYV3P9qFHlq82Rs7sLf9mV728YLIwyc8kHlSS+ujd3by8gdlHkOlW6nqL30uBlYVPhXz9TQVPHBr5S5FlyJrsjx/oDqUILd6c4MbRtgfIzXyxlMsao+e8Vds8yPL4p/ZTLZWbXC8Jnkbu0z9kdTWeumePUJZCfF3nET553/vXJ1ENuSPQ6PJ8VB8ll1N3ZVhIqEbgnc/AomDWJnTDPJcr1KwgY+a4axE8gmRolDgHMh5ewopdGkYcL6hwBeQjQ4+K5KO62XQ3IuWB4ThRxFSMHyA+aJlyy8LHiPInzoW0hjtCUWSSVi3EzyYyTyA2q55AqljsF3JNZY0KoLeFXaVUAZmJB+aI6VXAP4SeZGfvq1l4WAr2saUYJHz2WTnkb/kZ6nc91ZwWcZwBGrP6+n60rq+9GJwd91HM1Qo4nCjqQKeNJRFlbcxtoVmrs1zMo4E+ji5Z8/imEWsQS3ot0BIJwH6E0o1a74nFrFtDD4cD7RFAKxVgynDA5B9al4/J8pFvN4vjH/ptqlU2k4ubaOUfbUGrq4mq0einatEpdr8vd6ayjnIwX9f0pjSPtO/ht09WP5VTErmiWd1jbE0MTTzJEn1OcCnOuzC3tYbOM7YGfYcqqsIl061F7KpeaQYiQDp50DcyPPKkkylmY5YcuvL0rplLunfpHHCDjBr2/8K0tp5EDJEzKeoFX2lg8shMisqKcHbmfKiTeuoI/ZioTmM/SPuoSJoQhMl0Yjz4QSSfgVl5XRSPTxv8AIVHawtI8bKSqnbf2pX2itYLZYplcKWPAUJySOhHtX2fUBHHk+HfdifEaR6vJI75kJ7wHPx5VzZJpqjsxY2pXwMbC5lhAVJB9AJHD5+tGG4mbnI3xtSLTb3v2SHhZnXPCFPP+9FPqMcTFGWTiHTGK52mdaaGeVUqxKrxkIxK5JBPL7zVQafUpRboCI0/nSdCR/wBZpeNRuLh1gtoirSHhBPOi9VuTo8H7uhO5AaV/cU0vbMyl6Qw0+OG6lbu5VAiOOE8/T4or93MZOMyrzzjBrIQXbW8yyJ9Y+k+R9af2mqTXKKyyE55gYyD5V0wztqmzkydNFO0hjc2DzeJXXiAwBvvS8KVmCsMEHBBouK6lkfgW5UHycAfnXDcVyyyS3EQYbbjB+avDJWvRy5MKbtcg8385/euKKa1jZif2qPc+tfJLJVQstxE5HTPOrLJGqOeWGdt0Oezk3HZPGf8Alv8Agd/702rP9mXIuJ081B+4/wC9aCuPMqmzv6d3jRKz/aj+bB/lb9K0FIu1C+G3f1YflTwfcQdT9pnN7I0kyhZSiLCrKAcZzS6+neKAHjZiWAUMcjNWQ5ZRzOEHwKVa5egHhAAEK8OR1Y7k/A/OnL4oI/Jgp1iVpJlknkdSOpxxb9cdNqFk1XbCYHoKWrhm8QB2HOrll4RjZQeoFQas6U60i61uHnuzNLkxwKZMfl+NR7e+vWlkTEnhLsV2wvL9aqt/DE6MeHjUjnzq7Sn/APHrErEx9QetZ0aVlNlJJoutIbhCsltIOJRzHQj7qL1zWo9SuBNHEkZBx6kU4uOxg1C7EltciEPnjDqW+6jov+z/AE2KJhcXM8snCcEEIB6gU+THDMpp+qtpd6sqpHISv2s7e1datf8A7xvHulUIznkTnAArUxdg9NuLFCs1ykhH18QP4YoJexH7Dd8Ut2JYQMgBOEn33oC9mdFndpDE7cKxyKWRjyIBxmibGV7BGuZ8lW8KKB9WOtW60EiuTGCVjGwAoSVJJdOyuWSPw58s71nSKdspLQSmsEn+JjfoaMt7uW7nhgtMhpCeLkcDz35Uhe58IUeL3Ga1Wj6YtpB4xwzOoaVhtweSj1/3rSVMm3ehkHto4u6Z4pJAMM4iJ3+K+SGOaIrF+zZ6FDg/jQb22eABgwQ8Sg5G/rg71YXcgCSBHwMZzkn7633SRjtTDtEBtLx2n8ClMBjyzkVoI5Y5RmN1b2Oax6sinZJYv8pP6UbpjTSalEsUjSKPE5I+ke9E5uTtihBQVI0tLdfi73Ti2M92wb45H86ZVVOglieNuTAg0ounY5R7lRl5ZltYncZChNxn6vIVktUlY5Vjls+I+ZO5rQa3IYZO6POMcTD1z4fx3+Kyty3HMBW5u3QoKlZwNnb4qBgZQOIjO2R0r4T4296qk2b3rBsYx2DSPKvfqndoXy5xxeg9a70+2Nrrhh71JeAkcaHKn1BriBmuLdX4gMDhPv5190rbVV3B3NZZo9J0v6l+aOmWMksccYU433oDS/qX5/SmEiKcuR4gpANCE+Suw/4OP2/WqNT/APqfzoiyGLVB6UPqfL/SfzoYLk8/7QQd7cTSd6iCPGUJwz5ONh1xVdhcxxW8gdWaNl4ThdvSrdche4v3WPJYZOACcgc+VKYbm4WM20XiWUgcA+0dwPzNZce5FoZXjegvQdP/AGrU+9JLQW5DZ/qboK1srd2vdg+InLHzNCaVBFptrFDnxkE5x9TdT+gr7qEhtF7xvEMg7HmM71ruS0SpvZVqi3TWyi14j4vGFOGK+hr7ZrIHGElSIDH8U+Jvij4Z47yMEAKCPBjp70H+1LBfCO4BVQSD6VlZE0aeNph0MTO6qq8Tt9K+fv6VoLK0W0ixnidt3fzP9qU2N3DHd8UJUoSEc5zjJ2wfen1aUu4zKPayVXKyohZjhVGSfIVZWb7Yao1tCtnHzmUlz/hzjHzTMmb1S4k1C6kkVf5jcXsOSj7qXx6eBL3k7qQD9Iq6CcT3KRMeGMnxcPl1rSvpmni2dFVWkA28WTmpyk1pFoxT2wWws7O4tzGIQxI8WdgPYDnWa1/S20264f8AluOJPPHlTjRLiSymcTg4PhIxuCOVAdp9SF/eKgThEIK5J55rMLseSqFumy8DFDkh9vnpRGl8Q1dOIY3OaXISgyOYORTDS37zVYX/AKjmrMij0vS/qX5/SmLoDluoBFLtL+pfmmTDO+enKkgfJxbDFugoXU+X+k/nRkIxEooPU+X+n9aGC5PO+0M0kOov3bMpI5qcH2ofs93RveOVQxXZQehrrtOf/NG9BSZJXibjRiGBzRyh3TNnqUrRSRzw7xx7FR9nPP4r69xHeRFWOVbcHy9aX2eoCeEEjjLDBXzPr5VSX/ZZSqMO7bdSeSnyqbRWwzT7h7C5a2lzj6kxvn0FW6xcCZBKoBeP7Q8vI+vOl93KskW7HKnKknfP6D0rjEsyLhSExkAdRWa2O9Gu7NaPcLwz3amNBhkjPNj0J9K09LtBuze6Rbyscvw8D/5hsaY1ZKiMm29kNYDtpKTrpU/ZjQfma3xrz3tyCnaAn+qFD+YpmRDE7K0TL9RJ/OtFp+oIYQrHADZxw5XI5bedZdXwgxzRyKZwPG7+MFX5kg4z61KSLxZqZ4472EyFV40GQ42ztmsFNIZpXkI3Y5rXWNz3C8DSF488ts+1X3Flp+qZCwd3MeTrgVmMlF7HOLktGGK/wT570ToZP7zhU/1V3Ja3AlghIjDXBwnj/wAXDv5bjrU0lWj1pI2xxI5U4ORkVd8EFyegaDcSS3rKx2HEOHPLlitASAMk4FKtJiRJeJUUM2ckDc0L2ilu5Lc28cBcPISjRnfAG4IrMeAlyP1II8JBHpSTtJPJCY+A48J228RyNqF7Iy3C8SPC/BKA6ux2xyppq8aSAcaK2FyMjkc05LQLk857SYe+YY3IBpGw2xWk1qCSbVJ+6Cfw4+8bibGwPTz58qRX0MlvdyQyBQ6NhuFuIZ96a4B8n2ymMT43wennR0s4lQRqCxJyD5UvtLeW4aTu+H+EhkbiYDYc8Z5n0o5JmjLROgV1OG/6FZaNRfoKs7YPKrT5kOcLGvNj5U81VItOsUjJVruTBfHIHoB6AUgs9TaykMgUM+MAnp7UNcX0txMZJHJc9c8vamkJyNz2KuxItzCDjcSBfInY/pWoFYPsEkkuqyzAYjjhKsRyJJGB+BNbsUzJDWT7b6S18I7m2dDPCCrRk4LLz29R+taw0PcQxS57yNWPn1oA8ekV4pWWRGRjzDDGDRcMuYxxrkdCOYreX+jQXCkMiuvkwzj5pFP2Y7tiYHkj8gfEKTVm4uhfagPEGNxJnqNqLt5lgkDd+34Cqk0m7jlbvLMTZ5MpGPxo230i6YgskMA/9x/CpOLZVSSE3aB4Li/aVGCMUHEPM4oTRAP3rFhgd62/7st2GZEWR+rMoJNdp2eS4KNAiQ8LBuPgG/pVUqVEW92NNM+tfmkvay7nm1e306yVkuCOIOrcJbIO1aKGGHT4ss3E52LN19vIUsvpA1930ZPEOTeXtQhMQ6VLqGj61BY3QPHMAkeXzwKT0HL4rW6n0H+H9aWRuZLtJJnJYcn5kU6kgjvLccTcXk67EU2CPNe0KK2pvxMF260miiDsVBBr0ebs/wB1PLNMFnD4weAeHFDSaLZu4cRBWAxlQBQgZ53InC5BOMedRGC7cQxXoQ0e3TPDEjE8yygmvn7siz/wyf8AxigRg43A6gg/fR+maVPqdwEhwsefFK+yr/c+grZJpMbf+niHugo+302JFC8gOijAoAJ0aytdMsktrZgQN2Ynd26k0yHKgorGEfZJ9zRiKEUKowBQB//Z",validate=True)
    current=c.execute("SELECT m.id,m.content FROM avatars a JOIN media m ON m.id=a.media_id WHERE a.number=?",(n,)).fetchone()
    if current and current["content"]==raw: return
    aid=secrets.token_hex(16)
    c.execute("INSERT INTO media VALUES (?,?,?,?,?,?)",(aid,n,"botfather.jpg","image/jpeg",raw,len(raw)))
    c.execute("INSERT INTO avatars(number,media_id) VALUES (?,?) ON CONFLICT(number) DO UPDATE SET media_id=excluded.media_id",(n,aid))

def seed_bot_manager(c):
    c.execute("BEGIN IMMEDIATE")
    existing=c.execute("SELECT number FROM bot_manager WHERE id=1").fetchone()
    if existing:
        ensure_botfather_avatar(c,existing["number"])
        c.commit()
        return
    while True:
        d=f"{secrets.randbelow(100000000):08d}"
        n=f"TG-{d[:4]}-{d[4:]}"
        if not c.execute("SELECT 1 FROM accounts WHERE number=? UNION SELECT 1 FROM bots WHERE number=?",(n,n)).fetchone(): break
    username="botfather"
    while c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE",(username,)).fetchone():
        username="toxicgram_botfather_"+secrets.token_hex(3)
    c.execute("INSERT INTO bots(number,owner,token_hash) VALUES (?,?,?)",(n,"",digest("bot:"+secrets.token_urlsafe(48))))
    c.execute("INSERT INTO profiles(number,name) VALUES (?,?)",(n,"BotFather"))
    c.execute("INSERT INTO profile_details(number,username,bio) VALUES (?,?,?)",(n,username,"Official Powergram bot manager"))
    c.execute("INSERT INTO bot_manager VALUES (1,?)",(n,))
    ensure_botfather_avatar(c,n)
    c.commit()

@app.get("/v1/botfather")
def botfather_profile(request:Request):
    session(request)
    with db() as c:
        n=c.execute("SELECT number FROM bot_manager WHERE id=1").fetchone()["number"]
    return public_profile(n)

def manager_reply(owner,manager,value):
    if not allow("bot-manager:"+owner,30): return
    try:
        reply=manager_command(owner,value)
    except HTTPException as exc:
        reply=str(exc.detail)
    except (ValueError,sqlite3.IntegrityError):
        reply="Invalid request. Try /help."
    with db() as c:
        c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(manager,owner,reply,int(time.time())))

# Internal collectibles only: no blockchain, SIM or Telegram ownership.
COLLECTIBLE_NAME_PRICE=10000
COLLECTIBLE_NUMBER_PRICE=25000

def collectible_command(owner,command,args):
    now=int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,owner)
        state=money_state(c,owner)
        rate=state["stars_per_gram"]
        def gram_price(stars):
            return (stars*1000+rate-1)//rate
        if command=="/nft":
            return (f"💎 Toxic Collectibles\n1 Gram = {rate} Stars\n"
                    f"NFT-имя: {COLLECTIBLE_NAME_PRICE} Stars / {gram_price(COLLECTIBLE_NAME_PRICE)/1000:g} Gram\n"
                    f"NFT-номер +888: {COLLECTIBLE_NUMBER_PRICE} Stars / {gram_price(COLLECTIBLE_NUMBER_PRICE)/1000:g} Gram\n"
                    "/nftname @username — выбрать имя\n/nftnumber — случайный номер\n"
                    "/mynft — моя коллекция\nВнутренние коллекционные предметы, не блокчейн и не SIM.")
        if command=="/mynft":
            name=c.execute("SELECT username FROM collectible_names WHERE owner=?",(owner,)).fetchone()
            phone=c.execute("SELECT phone FROM collectible_numbers WHERE owner=?",(owner,)).fetchone()
            return "💎 Моя коллекция\nИмя: "+("@"+name[0] if name else "нет")+"\nНомер: "+(phone[0] if phone else "нет")
        if command in ("/nftname","/nftnumber"):
            kind="name" if command=="/nftname" else "number"
            table="collectible_names" if kind=="name" else "collectible_numbers"
            if c.execute("SELECT 1 FROM "+table+" WHERE owner=?",(owner,)).fetchone():
                return "У вас уже есть предмет этого типа. /mynft"
            if kind=="name":
                asset=args.lstrip("@").lower()
                if not re.fullmatch(r"[a-z0-9_]{5,32}",asset):
                    return "Используйте /nftname @username (5–32 символа: a-z, 0-9, _)."
                if c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE AND number<>?",(asset,owner)).fetchone() or c.execute("SELECT 1 FROM collectible_names WHERE username=?",(asset,)).fetchone():
                    return "Имя занято."
                stars=COLLECTIBLE_NAME_PRICE
            else:
                if args: return "Используйте /nftnumber без параметров."
                asset="+888000"+f"{secrets.randbelow(10000000):07d}"
                while c.execute("SELECT 1 FROM used_phones WHERE phone=? UNION SELECT 1 FROM phone_aliases WHERE phone=?",(asset,asset)).fetchone():
                    asset="+888000"+f"{secrets.randbelow(10000000):07d}"
                stars=COLLECTIBLE_NUMBER_PRICE
            c.execute("DELETE FROM collectible_orders WHERE owner=? AND result='' ",(owner,))
            order=secrets.token_hex(12)
            c.execute("INSERT INTO collectible_orders VALUES (?,?,?,?,?,?,?,'')",(order,owner,kind,asset,stars,rate,now+300))
            c.commit()
            return (f"💎 {asset}\nЦена: {stars} Stars или {gram_price(stars)/1000:g} Gram.\n"
                    f"Подтвердите покупку одной командой (5 минут):\n/nftbuy {order} stars\n/nftbuy {order} gram")
        order,_,currency=args.partition(" ")
        if currency not in ("stars","gram") or not re.fullmatch(r"[0-9a-f]{24}",order):
            return "Используйте команду подтверждения из предложения."
        row=c.execute("SELECT * FROM collectible_orders WHERE id=? AND owner=?",(order,owner)).fetchone()
        if not row: return "Предложение не найдено."
        if row["result"]: return row["result"]
        if row["expires"]<=now or row["rate"]!=rate: return "Предложение истекло или курс изменился. Создайте новое."
        asset=row["asset"]
        if row["kind"]=="name":
            if c.execute("SELECT 1 FROM collectible_names WHERE owner=? OR username=?",(owner,asset)).fetchone() or c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE AND number<>?",(asset,owner)).fetchone():
                return "Имя уже занято или коллекционное имя уже куплено."
            c.execute("INSERT INTO profile_details(number,username) VALUES (?,?) ON CONFLICT(number) DO UPDATE SET username=excluded.username",(owner,asset))
            c.execute("INSERT INTO collectible_names VALUES (?,?,?)",(asset,owner,now))
        else:
            if c.execute("SELECT 1 FROM collectible_numbers WHERE owner=? OR phone=?",(owner,asset)).fetchone() or c.execute("SELECT 1 FROM used_phones WHERE phone=? UNION SELECT 1 FROM phone_aliases WHERE phone=?",(asset,asset)).fetchone():
                return "Номер уже занят или коллекционный номер уже куплен."
            old=c.execute("SELECT phone FROM phone_aliases WHERE number=?",(owner,)).fetchone()
            if old: c.execute("INSERT OR IGNORE INTO used_phones VALUES (?)",(old[0],))
            c.execute("INSERT INTO used_phones VALUES (?)",(asset,))
            c.execute("INSERT INTO phone_aliases VALUES (?,?) ON CONFLICT(number) DO UPDATE SET phone=excluded.phone",(owner,asset))
            c.execute("INSERT INTO collectible_numbers VALUES (?,?,?)",(asset,owner,now))
        stars=row["stars"]
        grams=gram_price(stars)
        money_change(c,owner,-grams if currency=="gram" else 0,-stars if currency=="stars" else 0,"collectible_"+row["kind"])
        result=f"✅ Куплено: {asset}\nСписано: "+(f"{grams/1000:g} Gram" if currency=="gram" else f"{stars} Stars")+"\nПредмет активирован в профиле."
        c.execute("UPDATE collectible_orders SET result=? WHERE id=?",(result,order))
        c.commit()
        return result

def manager_command(owner,value):
    command,_,args=value.strip().partition(" ")
    command=command.lower()
    args=args.strip()
    if command in ("/nft","/nftname","/nftnumber","/nftbuy","/mynft"):
        return collectible_command(owner,command,args)
    help_text=("BotFather — Powergram\n/newbot — create a bot\n/mybots — list your bots\n"
               "/token @username — issue a new token\n/revoke @username — invalidate token\n"
               "/setname @username New name\n/setdescription @username Description\n/nft — коллекционные имена и номера +888\n/mynft — коллекция\n/cancel — cancel")
    with db() as c:
        if command in ("/start","/help","/cancel"):
            c.execute("DELETE FROM bot_manager_state WHERE owner=?",(owner,))
            return help_text if command!="/cancel" else "Cancelled."
        if command=="/newbot":
            c.execute("INSERT INTO bot_manager_state(owner,stage,name) VALUES (?,'name','') ON CONFLICT(owner) DO UPDATE SET stage='name',name=''",(owner,))
            return "Send the display name of your new bot."
        if command=="/mybots":
            rows=c.execute("SELECT p.name,d.username FROM bots b JOIN profiles p ON p.number=b.number JOIN profile_details d ON d.number=b.number WHERE b.owner=? ORDER BY d.username",(owner,)).fetchall()
            return "\n".join(f"{x['name']} — @{x['username']}" for x in rows) or "No bots yet. Use /newbot."
        if command in ("/token","/revoke","/setname","/setdescription"):
            username,_,new_value=args.partition(" ")
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT b.number FROM bots b JOIN profile_details d ON d.number=b.number WHERE b.owner=? AND d.username=? COLLATE NOCASE AND b.active=1",(owner,username.lstrip("@"))).fetchone()
            if not row: return "Bot not found. Use /mybots."
            n=row["number"]
            if command in ("/token","/revoke"):
                token=secrets.token_urlsafe(48)
                c.execute("UPDATE bots SET token_hash=? WHERE number=? AND owner=?",(digest("bot:"+token),n,owner))
                c.commit()
                return ("New token (previous token invalidated):\n"+token+"\nKeep it private and delete this message after copying.") if command=="/token" else "Token revoked. Use /token @username to issue another."
            new_value=new_value.strip()
            if not 1<=len(new_value)<=(64 if command=="/setname" else 160): return "Invalid length."
            if command=="/setname":
                c.execute("UPDATE profiles SET name=? WHERE number=?",(new_value,n))
            else:
                c.execute("UPDATE profile_details SET bio=? WHERE number=?",(new_value,n))
            c.commit()
            return "Saved."
        if command.startswith("/"): return help_text
        state=c.execute("SELECT stage,name FROM bot_manager_state WHERE owner=?",(owner,)).fetchone()
        if not state: return help_text
        if state["stage"]=="name":
            if not 1<=len(value.strip())<=64: return "Send a name of 1–64 characters."
            c.execute("UPDATE bot_manager_state SET stage='username',name=? WHERE owner=?",(value.strip(),owner))
            return "Now send a unique username ending in bot, e.g. example_bot."
        name=state["name"]
    if not allow("bot-create:"+owner,5): return "Too many requests. Try again later."
    result=create_owned_bot(owner,name,value)
    with db() as c:
        c.execute("DELETE FROM bot_manager_state WHERE owner=?",(owner,))
    return ("Bot created: @"+result["username"]+"\nAPI token:\n"+result["token"]+
            "\nKeep it private and delete this message after copying. Use Authorization: Bearer TOKEN with /bot/getMe.")


def validate_bot_markup(markup):
    from urllib.parse import urlsplit
    if markup is None: return None
    if not isinstance(markup,dict): raise HTTPException(400,"Invalid keyboard")
    rows=markup.get("inline_keyboard",markup.get("keyboard"))
    if not isinstance(rows,list) or len(rows)>10: raise HTTPException(400,"Invalid keyboard")
    inline="inline_keyboard" in markup
    for row in rows:
        if not isinstance(row,list) or not 1<=len(row)<=8: raise HTTPException(400,"Invalid keyboard row")
        for item in row:
            if not isinstance(item,dict) or not isinstance(item.get("text"),str) or not 1<=len(item["text"])<=128: raise HTTPException(400,"Invalid button")
            if not inline:
                if set(item)!={"text"}: raise HTTPException(400,"Unsupported reply button")
                continue
            keys=set(item)&{"callback_data","url","web_app"}
            if len(keys)!=1: raise HTTPException(400,"Invalid button action")
            key=next(iter(keys))
            if key=="callback_data":
                if not isinstance(item[key],str) or not 1<=len(item[key].encode())<=64: raise HTTPException(400,"Invalid callback")
            else:
                url=item[key].get("url") if key=="web_app" and isinstance(item[key],dict) else item[key]
                if not isinstance(url,str) or len(url)>2048: raise HTTPException(400,"Invalid URL")
                parsed=urlsplit(url)
                if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password: raise HTTPException(400,"HTTPS required")
    return markup

def bot_peer_check(c,bot,peer):
    require_peer(c,peer)
    if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(bot,peer,peer,bot)).fetchone(): raise HTTPException(403,"Messaging unavailable")
    if not c.execute("SELECT 1 FROM messages WHERE sender=? AND recipient=?",(peer,bot)).fetchone(): raise HTTPException(403,"User must contact bot first")

def bot_event(c,bot,user,payload):
    # Reserve a globally ordered update id using the existing message sequence,
    # then remove the placeholder so it never appears in a chat.
    mid=c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(user,bot,"",int(time.time()))).lastrowid
    c.execute("DELETE FROM messages WHERE id=?",(mid,))
    if "callback_query" in payload: payload["callback_query"]["id"]=str(mid)
    c.execute("INSERT INTO bot_events VALUES (?,?,?)",(mid,bot,json.dumps(payload,ensure_ascii=False)))
    return mid

@app.get("/v1/bots/chat/{number}")
def bot_chat_data(number:str,request:Request):
    _,user=session(request)
    bot=normalize_number(number)
    with db() as c:
        if not c.execute("SELECT 1 FROM bots WHERE number=? AND active=1",(bot,)).fetchone(): raise HTTPException(404,"Bot not found")
        commands=c.execute("SELECT commands FROM bot_commands WHERE number=?",(bot,)).fetchone()
        menu=c.execute("SELECT menu FROM bot_menu WHERE number=?",(bot,)).fetchone()
        rows=c.execute("SELECT k.message_id,k.markup FROM bot_markup k JOIN messages m ON m.id=k.message_id WHERE m.sender=? AND m.recipient=? ORDER BY m.id DESC LIMIT 100",(bot,user)).fetchall()
        invoices=c.execute("SELECT message_id,amount,title,paid FROM bot_invoices WHERE bot=? AND payer=? ORDER BY message_id DESC LIMIT 100",(bot,user)).fetchall()
        return {"commands":json.loads(commands["commands"]) if commands else [],"menu":json.loads(menu["menu"]) if menu else {"type":"default"},"keyboards":[{"message_id":x["message_id"],"reply_markup":json.loads(x["markup"])} for x in rows],"invoices":[dict(x) for x in invoices]}

class BotButtonPress(BaseModel):
    row:int=Field(ge=0,le=9)
    column:int=Field(ge=0,le=7)

@app.post("/v1/bot-buttons/{mid}")
def bot_button_press(mid:int,body:BotButtonPress,request:Request):
    _,user=session(request)
    if not allow("bot-button:"+user,60): raise HTTPException(429,"Too many requests")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT m.sender,k.markup FROM messages m JOIN bot_markup k ON k.message_id=m.id JOIN bots b ON b.number=m.sender WHERE m.id=? AND m.recipient=? AND b.active=1",(mid,user)).fetchone()
        if not row: raise HTTPException(404,"Button not found")
        bot=row["sender"]
        bot_peer_check(c,bot,user)
        markup=json.loads(row["markup"])
        try: item=markup.get("inline_keyboard",markup.get("keyboard"))[body.row][body.column]
        except IndexError: raise HTTPException(404,"Button not found")
        if "callback_data" in item:
            bot_event(c,bot,user,{"callback_query":{"from":bot_identity(c,user),"message":{"message_id":mid,"chat":{"id":user,"type":"private"}},"data":item["callback_data"]}})
        elif "web_app" in item or "url" in item:
            return {"url":item.get("url") or item["web_app"]["url"]}
        else:
            c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(user,bot,item["text"],int(time.time())))
        c.commit()
        return {"ok":True}

class BotPaymentConfirm(BaseModel):
    amount:int=Field(gt=0,le=1000000)

@app.post("/v1/bot-invoices/{mid}/pay")
def bot_pay(mid:int,body:BotPaymentConfirm,request:Request):
    _,user=session(request)
    if not allow("bot-pay:"+user,20): raise HTTPException(429,"Too many requests")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT i.* FROM bot_invoices i JOIN bots b ON b.number=i.bot JOIN messages m ON m.id=i.message_id WHERE i.message_id=? AND i.payer=? AND b.active=1 AND NOT EXISTS(SELECT 1 FROM account_freezes f WHERE f.number=i.owner OR f.number=i.bot)",(mid,user)).fetchone()
        if not row: raise HTTPException(404,"Invoice not found")
        if row["amount"]!=body.amount: raise HTTPException(409,"Amount changed")
        if row["paid"]: return {"ok":True,"already_paid":True}
        bot_peer_check(c,row["bot"],user)
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(user,))
        c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(row["owner"],))
        if not c.execute("UPDATE wallets SET balance=balance-? WHERE number=? AND balance>=?",(body.amount,user,body.amount)).rowcount: raise HTTPException(409,"Insufficient stars")
        c.execute("UPDATE wallets SET balance=balance+? WHERE number=?",(body.amount,row["owner"]))
        c.execute("UPDATE bot_invoices SET paid=1 WHERE message_id=?",(mid,))
        bot_event(c,row["bot"],user,{"message":{"from":bot_identity(c,user),"chat":{"id":user,"type":"private"},"successful_payment":{"currency":"XTR","total_amount":body.amount,"invoice_payload":row["payload"],"toxicgram_payment_charge_id":str(mid)}}})
        c.commit()
    return {"ok":True,"already_paid":False}


def freeze_status(c,n):
    row=c.execute("SELECT reason,created FROM account_freezes WHERE number=?",(n,)).fetchone()
    return {"frozen":bool(row),"reason":row["reason"] if row else "","since":row["created"] if row else 0}

def seed_account_notice_sender(c):
    c.execute("BEGIN IMMEDIATE")
    if not c.execute("SELECT 1 FROM account_notice_sender WHERE id=1").fetchone():
        while True:
            d=f"{secrets.randbelow(100000000):08d}"
            n=f"TG-{d[:4]}-{d[4:]}"
            if not c.execute("SELECT 1 FROM accounts WHERE number=? UNION SELECT 1 FROM bots WHERE number=?",(n,n)).fetchone(): break
        username="toxicgram_support"
        while c.execute("SELECT 1 FROM profile_details WHERE username=? COLLATE NOCASE",(username,)).fetchone():
            username="toxicgram_support_"+secrets.token_hex(3)
        c.execute("INSERT INTO bots(number,owner,token_hash) VALUES (?,?,?)",(n,"",digest("bot:"+secrets.token_urlsafe(48))))
        c.execute("INSERT INTO profiles(number,name) VALUES (?,?)",(n,"Powergram"))
        c.execute("INSERT INTO profile_details(number,username,bio) VALUES (?,?,?)",(n,username,"Официальные системные уведомления Powergram"))
        c.execute("INSERT INTO account_notice_sender VALUES (1,?)",(n,))
    c.execute("UPDATE profiles SET name='Powergram' WHERE number=(SELECT number FROM account_notice_sender WHERE id=1) AND name='Toxicgram'")
    c.execute("UPDATE profile_details SET bio=replace(bio,'Toxicgram','Powergram') WHERE number=(SELECT number FROM account_notice_sender WHERE id=1)")
    c.commit()

def account_notice(c,n,message,now):
    sender=c.execute("SELECT number FROM account_notice_sender WHERE id=1").fetchone()["number"]
    c.execute("INSERT INTO messages(sender,recipient,body,created) VALUES (?,?,?,?)",(sender,n,message,now))


# Powergram virtual Gram: integer thousandths, no blockchain or real payments.
MONEY_MAX=1000000000000

def money_state(c,n):
    g=c.execute("SELECT balance FROM gram_wallets WHERE number=?",(n,)).fetchone()
    w=c.execute("SELECT balance FROM wallets WHERE number=?",(n,)).fetchone()
    rate=c.execute("SELECT rate FROM money_config WHERE id=1").fetchone()[0]
    return {"gram_milli":g[0] if g else 0,"stars":w[0] if w else 1000,"stars_per_gram":rate,"virtual":True}

def money_change(c,n,g,s,kind,peer=""):
    c.execute("INSERT OR IGNORE INTO gram_wallets(number) VALUES (?)",(n,))
    c.execute("INSERT OR IGNORE INTO wallets(number) VALUES (?)",(n,))
    if not c.execute("UPDATE gram_wallets SET balance=balance+? WHERE number=? AND balance+? BETWEEN 0 AND ?",(g,n,g,MONEY_MAX)).rowcount: raise HTTPException(409,"Insufficient Gram or balance limit")
    if not c.execute("UPDATE wallets SET balance=balance+? WHERE number=? AND balance+? BETWEEN 0 AND 1000000000",(s,n,s)).rowcount: raise HTTPException(409,"Insufficient Stars or balance limit")
    c.execute("INSERT INTO money_ledger(number,kind,gram_delta,stars_delta,peer,created) VALUES (?,?,?,?,?,?)",(n,kind,g,s,peer,int(time.time())))

def money_active(c,n):
    if not c.execute("SELECT 1 FROM registrations WHERE number=?",(n,)).fetchone(): raise HTTPException(404,"Registered account required")
    if c.execute("SELECT 1 FROM account_freezes WHERE number=?",(n,)).fetchone(): raise HTTPException(403,"ACCOUNT_FROZEN")

class MoneyOrder(BaseModel):
    request_id:str=Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")

class GramTransfer(MoneyOrder):
    recipient:str=Field(min_length=1,max_length=40)
    gram_milli:int=Field(gt=0,le=MONEY_MAX,strict=True)

class MoneyExchange(MoneyOrder):
    direction:str=Field(pattern=r"^(gram_to_stars|stars_to_gram)$")
    grams:int=Field(gt=0,le=1000000,strict=True)
    expected_rate:int=Field(gt=0,le=1000000,strict=True)

def money_order(c,n,kind,body):
    sig=hashlib.sha256(json.dumps([kind,body.model_dump()],sort_keys=True).encode()).hexdigest()
    row=c.execute("SELECT signature,result FROM money_orders WHERE number=? AND request_id=?",(n,body.request_id)).fetchone()
    if row and row["signature"]!=sig: raise HTTPException(409,"Order mismatch")
    return sig,json.loads(row["result"]) if row else None

def money_finish(c,n,body,sig):
    result=money_state(c,n)
    c.execute("INSERT INTO money_orders VALUES (?,?,?,?)",(n,body.request_id,sig,json.dumps(result)))
    c.commit()
    return result

@app.get("/v1/money")
def money_get(request:Request):
    _,n=session(request)
    with db() as c:return money_state(c,n)

@app.get("/v1/money/history")
def money_history(request:Request,before:int=0,limit:int=50):
    _,n=session(request)
    with db() as c:
        rows=c.execute("SELECT id,kind,gram_delta,stars_delta,peer,created FROM money_ledger WHERE number=? AND (?=0 OR id<?) ORDER BY id DESC LIMIT ?",(n,before,before,max(1,min(limit,100)))).fetchall()
        return {"transactions":[dict(x) for x in rows]}

@app.post("/v1/money/transfer")
def money_transfer(body:GramTransfer,request:Request):
    _,n=session(request)
    if not allow("money:"+n,30): raise HTTPException(429,"Too many requests")
    peer=normalize_number(body.recipient)
    if peer==n: raise HTTPException(400,"Cannot transfer to yourself")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        sig,prior=money_order(c,n,"transfer",body)
        if prior is not None:return prior
        money_active(c,peer)
        if c.execute("SELECT 1 FROM blocks WHERE (owner=? AND peer=?) OR (owner=? AND peer=?)",(n,peer,peer,n)).fetchone(): raise HTTPException(403,"Transfer unavailable")
        money_change(c,n,-body.gram_milli,0,"transfer_out",peer)
        money_change(c,peer,body.gram_milli,0,"transfer_in",n)
        return money_finish(c,n,body,sig)

@app.post("/v1/money/exchange")
def money_exchange(body:MoneyExchange,request:Request):
    _,n=session(request)
    if not allow("money:"+n,30): raise HTTPException(429,"Too many requests")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        sig,prior=money_order(c,n,"exchange",body)
        if prior is not None:return prior
        rate=money_state(c,n)["stars_per_gram"]
        if rate!=body.expected_rate: raise HTTPException(412,"Exchange rate changed")
        sign=1 if body.direction=="stars_to_gram" else -1
        money_change(c,n,sign*body.grams*1000,-sign*body.grams*rate,body.direction)
        return money_finish(c,n,body,sig)

class AdminGram(AdminAction):
    delta_milli:int=Field(ge=-MONEY_MAX,le=MONEY_MAX,strict=True)

@app.post("/v1/admin/users/{number}/gram")
def admin_gram(number:str,body:AdminGram,request:Request):
    admin_auth(request)
    if not body.delta_milli or not body.reason.strip(): raise HTTPException(400,"Specify amount and reason")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM accounts WHERE number=?",(number,)).fetchone(): raise HTTPException(404,"Account not found")
        sig,prior=admin_replay(c,number,"gram.adjust",body)
        if prior is not None:return prior
        before=money_state(c,number)["gram_milli"]
        money_change(c,number,body.delta_milli,0,"admin_adjust")
        return admin_finish(c,number,"gram.adjust",body,sig,{"ok":True,"before":before,"delta_milli":body.delta_milli,"gram_milli":before+body.delta_milli})

class AdminMoneyRate(BaseModel):
    stars_per_gram:int=Field(gt=0,le=1000000,strict=True)

@app.get("/v1/admin/money")
def admin_money_get(request:Request):
    admin_auth(request)
    with db() as c:return {"stars_per_gram":c.execute("SELECT rate FROM money_config WHERE id=1").fetchone()[0]}

@app.put("/v1/admin/money")
def admin_money_rate(body:AdminMoneyRate,request:Request):
    admin_auth(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE money_config SET rate=? WHERE id=1",(body.stars_per_gram,))
        c.execute("INSERT INTO admin_audit(action,kind,created) VALUES (?,?,?)",("money.rate",str(body.stars_per_gram),int(time.time())))
        c.commit()
    return {"stars_per_gram":body.stars_per_gram}


@app.get("/v1/admin/topups")
def admin_topups(request:Request):
    admin_auth(request)
    with db() as c:
        payments=c.execute("SELECT id,number,currency_kind,xtr,toxic_stars,gram_milli,created,paid_at FROM registration_bot_payments ORDER BY created DESC LIMIT 100").fetchall()
        review=c.execute("SELECT json_extract(payload,'$.invoice_payload') AS invoice,reason,created FROM registration_bot_payment_review ORDER BY created DESC LIMIT 100").fetchall()
        return {"payments":[dict(x) for x in payments],"review":[dict(x) for x in review]}


class AdminLauncherDefault(BaseModel):
    icon:str=Field(pattern=r"^(DEFAULT|VINTAGE|AQUA)$")

@app.get("/v1/admin/launcher")
def admin_launcher_get(request:Request):
    admin_auth(request)
    with db() as c:return {"icon":c.execute("SELECT default_icon FROM launcher_config WHERE id=1").fetchone()[0]}

@app.put("/v1/admin/launcher")
def admin_launcher_set(body:AdminLauncherDefault,request:Request):
    admin_auth(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE launcher_config SET default_icon=? WHERE id=1",(body.icon,))
        c.execute("INSERT INTO admin_audit(action,kind,created) VALUES (?,?,?)",("launcher.default",body.icon,int(time.time())))
        c.commit()
    return {"icon":body.icon}


class ProfileEffect(BaseModel):
    effect:str=Field(pattern=r"^(none|aurora|gold|neon|ice)$")

@app.put("/v1/profile/effect")
def set_profile_effect(body:ProfileEffect,request:Request):
    _,n=session(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        money_active(c,n)
        c.execute("INSERT INTO profile_effects VALUES (?,?) ON CONFLICT(number) DO UPDATE SET effect=excluded.effect",(n,body.effect))
        c.commit()
    return {"effect":body.effect}


@app.get("/v1/admin/ideas")
def admin_ideas_status(request:Request):
    admin_auth(request)
    with db() as c:
        owner=c.execute("SELECT owner_id FROM ideas_config WHERE id=1").fetchone()[0]
        pending=c.execute("SELECT COUNT(*) FROM ideas_inbox WHERE delivered=0").fetchone()[0]
    return {"owner_id":owner,"pending":pending}

@app.post("/v1/admin/ideas/link")
def admin_ideas_link(request:Request):
    admin_auth(request)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        token=ideas_create_link(c)
        c.commit()
    return {"command":"/ideas_link "+token,"expires_in":600}


# Curated Python plugin catalog. No uploaded executable code and no auto-install.
PYTHON_PLUGIN_CATALOG = (
    {"id":"toxic.sdk.demo","name":"Toxic Python Demo","version":"1.0","sdk":1,
     "description":"Проверка интерпретатора и жизненного цикла SDK.",
     "source":'from toxicgram_plugin import BasePlugin\n\nclass Demo(BasePlugin):\n    def on_plugin_load(self):\n        print("Python SDK loaded")\n    def on_event(self, event, context):\n        return "Powergram Python: " + str(sum(range(1, 11)))\n    def on_plugin_unload(self):\n        print("Plugin unloaded")\n'},
)

@app.get("/v1/plugins/python")
def python_plugin_catalog(request:Request):
    session(request)
    return {"sdk":1,"runtime":"CPython 3.11","plugins":[{**item,"sha256":hashlib.sha256(item["source"].encode("utf-8")).hexdigest()} for item in PYTHON_PLUGIN_CATALOG]}
