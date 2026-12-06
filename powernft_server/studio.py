"""PowerNFT Studio: isolated, non-redeemable demo economy and opt-in social space."""
import json, time, uuid, re, sqlite3
from pathlib import Path
from fastapi import HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

def install(app, db, user, is_admin, Design):
    def now(): return int(time.time())
    def fail(code, message): raise HTTPException(code,message)
    def dump(o): return json.dumps(o,ensure_ascii=False,separators=(",",":"))
    def new_id(): return uuid.uuid4().hex
    def design_dict(d):
        data=d.model_dump();data["gift_id"]=str(data["gift_id"]);return data
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS pn_accounts(uid INTEGER PRIMARY KEY, stars INTEGER NOT NULL CHECK(stars>=0), gram INTEGER NOT NULL CHECK(gram>=0), settings TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_items(id TEXT PRIMARY KEY, owner INTEGER NOT NULL, design TEXT NOT NULL, level INTEGER NOT NULL DEFAULT 0, folder TEXT NOT NULL DEFAULT '', hidden INTEGER NOT NULL DEFAULT 0, pinned INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS pn_owner ON pn_items(owner,created);
        CREATE TABLE IF NOT EXISTS pn_folders(owner INTEGER NOT NULL,name TEXT NOT NULL,PRIMARY KEY(owner,name));
        CREATE TABLE IF NOT EXISTS pn_listings(item TEXT PRIMARY KEY, seller INTEGER NOT NULL, currency TEXT NOT NULL, amount INTEGER NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_offers(id TEXT PRIMARY KEY,item TEXT NOT NULL,buyer INTEGER NOT NULL,seller INTEGER NOT NULL,currency TEXT NOT NULL,amount INTEGER NOT NULL,state TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS pn_offer_parties ON pn_offers(seller,buyer,state);
        CREATE TABLE IF NOT EXISTS pn_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER NOT NULL,currency TEXT NOT NULL,delta INTEGER NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS pn_ledger_uid ON pn_ledger(uid,id);
        CREATE TABLE IF NOT EXISTS pn_ops(uid INTEGER NOT NULL,nonce TEXT NOT NULL,result TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(uid,nonce));
        CREATE TABLE IF NOT EXISTS pn_bans(uid INTEGER PRIMARY KEY,admin INTEGER NOT NULL,reason TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_admin_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,admin INTEGER NOT NULL,target INTEGER NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_channels(id TEXT PRIMARY KEY,owner INTEGER NOT NULL,title TEXT NOT NULL,description TEXT NOT NULL,theme TEXT NOT NULL,metrics TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,public INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS pn_posts(id TEXT PRIMARY KEY,channel TEXT NOT NULL,author INTEGER NOT NULL,body TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_comments(id TEXT PRIMARY KEY,post TEXT NOT NULL,author INTEGER NOT NULL,body TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pn_messages(id TEXT PRIMARY KEY,sender INTEGER NOT NULL,recipient INTEGER NOT NULL,body TEXT NOT NULL,created INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS pn_message_parties ON pn_messages(sender,recipient,created);
        CREATE TABLE IF NOT EXISTS pn_blocks(owner INTEGER NOT NULL,target INTEGER NOT NULL,PRIMARY KEY(owner,target));
        """)

    class Settings(BaseModel):
        model_config=ConfigDict(extra="forbid")
        language:Literal["ru","en"]="ru"
        theme:Literal["system","dark","light","ocean"]="system"
        public:bool=False
        allow_messages:bool=False
        alias:str=Field(default="",max_length=40)
        display_username:str=Field(default="",pattern=r"^(?:[A-Za-z0-9_]{3,32})?$")
        display_number:str=Field(default="",pattern=r"^(?:\+?[0-9 ]{4,24})?$")
        display_id:str=Field(default="",pattern=r"^[0-9]{0,20}$")
        premium:bool=False
        emoji:str=Field(default="",max_length=24)
        reaction:str=Field(default="",max_length=24)
        rating:int=Field(default=0,ge=0,le=9999)
        contour:Literal["none","cyan","gold","violet"]="none"
        status:str=Field(default="",max_length=32)

    class Metrics(BaseModel):
        model_config=ConfigDict(extra="forbid")
        subscribers:int=Field(default=0,ge=0,le=10**9)
        views:int=Field(default=0,ge=0,le=10**9)
        reactions:int=Field(default=0,ge=0,le=10**9)
        stars:int=Field(default=0,ge=0,le=10**9)
        boosts:int=Field(default=0,ge=0,le=10**9)
        gifts:int=Field(default=0,ge=0,le=10**9)
        growth_per_day:int=Field(default=0,ge=0,le=10**6)

    class Action(BaseModel):
        model_config=ConfigDict(extra="forbid")
        nonce:str=Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")
        op:str=Field(max_length=32)
        item:str=Field(default="",max_length=32)
        second:str=Field(default="",max_length=32)
        offer:str=Field(default="",max_length=32)
        target:int=Field(default=0,ge=0,lt=2**53)
        currency:Literal["stars","gram"]="stars"
        amount:int=Field(default=0,ge=0,le=10**8)
        design:Design|None=None
        name:str=Field(default="",max_length=48)
        settings:Settings|None=None
        hidden:bool=False
        pinned:bool=False
        channel:str=Field(default="",max_length=32)
        post:str=Field(default="",max_length=32)
        body:str=Field(default="",max_length=2000)
        description:str=Field(default="",max_length=280)
        theme:Literal["system","dark","light","ocean"]="system"
        public:bool=False
        metrics:Metrics|None=None

    def ensure(c,uid):
        added=c.execute("INSERT OR IGNORE INTO pn_accounts VALUES(?,?,?,?)",(uid,10000,1000,dump(Settings().model_dump()))).rowcount
        if added:
            for currency,amount in (("stars",10000),("gram",1000)):
                c.execute("INSERT INTO pn_ledger(uid,currency,delta,kind,ref,created) VALUES(?,?,?,?,?,?)",(uid,currency,amount,"starter","",now()))

    def banned(c,uid):
        return c.execute("SELECT 1 FROM pn_bans WHERE uid=?",(uid,)).fetchone() is not None

    def active(c,uid):
        if banned(c,uid): fail(403,"PowerNFT account suspended")

    def account(c,uid):
        row=c.execute("SELECT stars,gram,settings FROM pn_accounts WHERE uid=?",(uid,)).fetchone()
        if not row: fail(404,"PowerNFT user not registered")
        return {"stars":row[0],"gram":row[1],"settings":json.loads(row[2])}

    def change(c,uid,currency,delta,kind,ref=""):
        if currency not in ("stars","gram"): fail(422,"Currency")
        row=c.execute("SELECT "+currency+" FROM pn_accounts WHERE uid=?",(uid,)).fetchone()
        if not row: fail(404,"PowerNFT user not registered")
        if not 0<=row[0]+delta<=10**12: fail(409,"Insufficient demo balance or balance limit")
        c.execute("UPDATE pn_accounts SET "+currency+"="+currency+"+? WHERE uid=?",(delta,uid))
        c.execute("INSERT INTO pn_ledger(uid,currency,delta,kind,ref,created) VALUES(?,?,?,?,?,?)",(uid,currency,delta,kind,ref,now()))

    def item(c,i,owner=None):
        row=c.execute("SELECT id,owner,design,level,folder,hidden,pinned,created FROM pn_items WHERE id=?",(i,)).fetchone()
        if not row or (owner is not None and row[1]!=owner): fail(404,"Collectible not found")
        d=json.loads(row[2]);d["gift_id"]=str(d["gift_id"])
        return {"id":row[0],"owner":row[1],"design":d,"level":row[3],"folder":row[4],"hidden":bool(row[5]),"pinned":bool(row[6]),"created":row[7]}

    def slots(c,uid):
        if c.execute("SELECT count(*) FROM pn_items WHERE owner=?",(uid,)).fetchone()[0]>=200: fail(409,"Inventory limit: 200")

    def mint(c,uid,d,level=0):
        slots(c,uid)
        i=new_id()
        c.execute("INSERT INTO pn_items(id,owner,design,level,created) VALUES(?,?,?,?,?)",(i,uid,dump(d),level,now()))
        return i

    def clear_status(c,uid,i):
        a=account(c,uid)["settings"]
        if a["status"]==i:
            a["status"]=""
            c.execute("UPDATE pn_accounts SET settings=? WHERE uid=?",(dump(a),uid))

    def invalidate(c,i):
        c.execute("DELETE FROM pn_listings WHERE item=?",(i,))
        c.execute("UPDATE pn_offers SET state='cancelled' WHERE item=? AND state='open'",(i,))

    def move(c,i,seller,buyer,kind,currency=None,price=0):
        item(c,i,seller)
        if seller==buyer: fail(422,"Choose another user")
        active(c,seller); active(c,buyer)
        if blocked(c,seller,buyer): fail(403,"Interaction blocked")
        account(c,buyer); slots(c,buyer)
        if currency:
            change(c,buyer,currency,-price,kind,i)
            change(c,seller,currency,price,kind,i)
        clear_status(c,seller,i); invalidate(c,i)
        c.execute("UPDATE pn_items SET owner=?,folder='',pinned=0,hidden=0 WHERE id=?",(buyer,i))

    def channel(c,id,uid=None,write=False):
        row=c.execute("SELECT id,owner,title,description,theme,metrics,created,updated,public FROM pn_channels WHERE id=?",(id,)).fetchone()
        if not row or (write and row[1]!=uid) or (not write and row[1]!=uid and not row[8]): fail(404,"Channel not found")
        active(c,row[1])
        m=json.loads(row[5])
        days=max(0,now()-row[7])/86400
        n=int(days*m["growth_per_day"])
        # Deterministic simulation, not real engagement or background traffic.
        for key,mult in (("subscribers",1),("views",3),("reactions",1)):
            m[key]=min(10**9,m[key]+n*mult)
        return {"id":row[0],"owner":row[1],"title":row[2],"description":row[3],"theme":row[4],"metrics":m,"created":row[6],"public":bool(row[8])}

    def text_required(s):
        if not s.strip(): fail(422,"Enter text")
        return s.strip()

    def blocked(c,a,b):
        return c.execute("SELECT 1 FROM pn_blocks WHERE (owner=? AND target=?) OR (owner=? AND target=?)",(a,b,b,a)).fetchone() is not None

    def market(c):
        rows=c.execute("SELECT l.item,l.currency,l.amount,l.created FROM pn_listings l JOIN pn_items i ON i.id=l.item LEFT JOIN pn_bans b ON b.uid=l.seller WHERE b.uid IS NULL ORDER BY l.created DESC LIMIT 100").fetchall()
        return [dict(item(c,r[0]),currency=r[1],amount=r[2],listed=r[3]) for r in rows]

    def snapshot(c,uid):
        a=account(c,uid)
        ids=c.execute("SELECT id FROM pn_items WHERE owner=? ORDER BY pinned DESC,created DESC LIMIT 200",(uid,)).fetchall()
        ledger=c.execute("SELECT currency,delta,kind,ref,created FROM pn_ledger WHERE uid=? ORDER BY id DESC LIMIT 100",(uid,)).fetchall()
        offers=c.execute("SELECT id,item,buyer,seller,currency,amount,state,created FROM pn_offers WHERE buyer=? OR seller=? ORDER BY created DESC LIMIT 100",(uid,uid)).fetchall()
        channels=c.execute("SELECT id FROM pn_channels WHERE owner=? LIMIT 20",(uid,)).fetchall()
        return dict(a,uid=uid,admin=is_admin(uid),items=[item(c,x[0]) for x in ids],folders=[x[0] for x in c.execute("SELECT name FROM pn_folders WHERE owner=? ORDER BY name",(uid,))],ledger=[dict(zip(("currency","delta","kind","ref","created"),x)) for x in ledger],offers=[dict(zip(("id","item","buyer","seller","currency","amount","state","created"),x)) for x in offers],channels=[channel(c,x[0],uid) for x in channels],market=market(c),rate={"gram_usd":0.02,"kind":"fixed_simulation"},kind="powernft_demo_no_cash_value")

    def perform(c,u,p):
        op=p.op
        if op=="settings":
            if p.settings is None: fail(422,"Settings required")
            s=p.settings.model_dump()
            if s["status"]:
                i=item(c,s["status"],u)
                if i["hidden"]: fail(409,"Hidden collectible cannot be status")
            c.execute("UPDATE pn_accounts SET settings=? WHERE uid=?",(dump(s),u))
        elif op=="reset_settings":
            c.execute("UPDATE pn_accounts SET settings=? WHERE uid=?",(dump(Settings().model_dump()),u))
        elif op=="mint":
            if p.design is None: fail(422,"Choose a design in the native editor")
            change(c,u,"stars",-100,"mint")
            return {"item":mint(c,u,design_dict(p.design))}
        elif op in ("upgrade","craft"):
            i=item(c,p.item,u)
            if p.design is None or str(p.design.gift_id)!=i["design"]["gift_id"]: fail(422,"Use attributes of the same gift collection")
            if c.execute("SELECT 1 FROM pn_listings WHERE item=?",(p.item,)).fetchone(): fail(409,"Cancel listing first")
            if op=="upgrade":
                if i["level"]>=20: fail(409,"Maximum level")
                change(c,u,"stars",-50,"upgrade",p.item)
                invalidate(c,p.item)
                c.execute("UPDATE pn_items SET design=?,level=level+1 WHERE id=?",(dump(design_dict(p.design)),p.item))
            else:
                j=item(c,p.second,u)
                if p.item==p.second or j["design"]["gift_id"]!=i["design"]["gift_id"]: fail(422,"Choose two different items from the same collection")
                if c.execute("SELECT 1 FROM pn_listings WHERE item=?",(p.second,)).fetchone(): fail(409,"Cancel listing first")
                change(c,u,"stars",-75,"craft")
                for k in (p.item,p.second):
                    clear_status(c,u,k); invalidate(c,k); c.execute("DELETE FROM pn_items WHERE id=?",(k,))
                return {"item":mint(c,u,design_dict(p.design),min(20,max(i["level"],j["level"])+1))}
        elif op=="gift":
            move(c,p.item,u,p.target,"gift")
        elif op=="list":
            i=item(c,p.item,u)
            if i["hidden"] or p.amount<=0: fail(422,"Unhide collectible and enter positive price")
            c.execute("INSERT INTO pn_listings VALUES(?,?,?,?,?) ON CONFLICT(item) DO UPDATE SET currency=excluded.currency,amount=excluded.amount,created=excluded.created",(p.item,u,p.currency,p.amount,now()))
        elif op=="unlist":
            item(c,p.item,u); c.execute("DELETE FROM pn_listings WHERE item=?",(p.item,))
        elif op=="buy":
            r=c.execute("SELECT seller,currency,amount FROM pn_listings WHERE item=?",(p.item,)).fetchone()
            if not r: fail(404,"Listing unavailable")
            if r[1]!=p.currency or r[2]!=p.amount: fail(409,"Price changed; refresh")
            move(c,p.item,r[0],u,"market",r[1],r[2])
        elif op=="offer":
            i=item(c,p.item)
            if i["hidden"] or i["owner"]==u or p.amount<=0: fail(422,"Invalid offer")
            active(c,i["owner"])
            if blocked(c,u,i["owner"]): fail(403,"Interaction blocked")
            if not account(c,i["owner"])["settings"]["public"] and not c.execute("SELECT 1 FROM pn_listings WHERE item=?",(p.item,)).fetchone(): fail(404,"Collectible not public")
            if account(c,u)[p.currency]<p.amount: fail(409,"Insufficient demo balance")
            if c.execute("SELECT count(*) FROM pn_offers WHERE buyer=? AND state='open'",(u,)).fetchone()[0]>=30: fail(409,"Open offer limit")
            o=new_id();c.execute("INSERT INTO pn_offers VALUES(?,?,?,?,?,?,?,?)",(o,p.item,u,i["owner"],p.currency,p.amount,"open",now()))
            return {"offer":o}
        elif op in ("accept","decline","cancel_offer"):
            r=c.execute("SELECT item,buyer,seller,currency,amount,state FROM pn_offers WHERE id=?",(p.offer,)).fetchone()
            if not r or r[5]!="open": fail(404,"Offer unavailable")
            if (r[1] if op=="cancel_offer" else r[2])!=u: fail(403,"Not your offer")
            if op=="accept":
                move(c,r[0],r[2],r[1],"offer",r[3],r[4])
            c.execute("UPDATE pn_offers SET state=? WHERE id=?",("accepted" if op=="accept" else "declined" if op=="decline" else "cancelled",p.offer))
        elif op=="folder_create":
            name=text_required(p.name)
            if c.execute("SELECT count(*) FROM pn_folders WHERE owner=?",(u,)).fetchone()[0]>=30: fail(409,"Folder limit")
            c.execute("INSERT OR IGNORE INTO pn_folders VALUES(?,?)",(u,name))
        elif op=="folder_delete":
            c.execute("DELETE FROM pn_folders WHERE owner=? AND name=?",(u,p.name))
            c.execute("UPDATE pn_items SET folder='' WHERE owner=? AND folder=?",(u,p.name))
        elif op=="organize":
            item(c,p.item,u)
            if p.name and not c.execute("SELECT 1 FROM pn_folders WHERE owner=? AND name=?",(u,p.name)).fetchone(): fail(404,"Folder not found")
            if p.hidden:
                clear_status(c,u,p.item); invalidate(c,p.item)
            c.execute("UPDATE pn_items SET folder=?,hidden=?,pinned=? WHERE id=?",(p.name,int(p.hidden),int(p.pinned and not p.hidden),p.item))
        elif op=="exchange":
            # 1 demo GRAM = 5 demo Stars; integer-only and symmetric.
            if p.amount<=0: fail(422,"Positive quantity required")
            if p.currency=="gram":
                change(c,u,"gram",-p.amount,"exchange");change(c,u,"stars",p.amount*5,"exchange")
            else:
                if p.amount%5: fail(422,"Stars must be a multiple of 5")
                change(c,u,"stars",-p.amount,"exchange");change(c,u,"gram",p.amount//5,"exchange")
        elif op=="premium_gift":
            if p.target==u: fail(422,"Choose another user")
            active(c,p.target); a=account(c,p.target)["settings"]
            if blocked(c,u,p.target): fail(403,"Interaction blocked")
            if a["premium"]: fail(409,"Already enabled")
            change(c,u,"stars",-250,"premium_gift",str(p.target));a["premium"]=True
            c.execute("UPDATE pn_accounts SET settings=? WHERE uid=?",(dump(a),p.target))
        elif op=="channel_create":
            if c.execute("SELECT count(*) FROM pn_channels WHERE owner=?",(u,)).fetchone()[0]>=20: fail(409,"Channel limit")
            id=new_id()
            c.execute("INSERT INTO pn_channels VALUES(?,?,?,?,?,?,?,?,?)",(id,u,text_required(p.name),p.description,p.theme,dump((p.metrics or Metrics()).model_dump()),now(),now(),int(p.public)))
            return {"channel":id}
        elif op=="channel_edit":
            channel(c,p.channel,u,True)
            c.execute("UPDATE pn_channels SET title=?,description=?,theme=?,metrics=?,updated=?,public=? WHERE id=?",(text_required(p.name),p.description,p.theme,dump((p.metrics or Metrics()).model_dump()),now(),int(p.public),p.channel))
        elif op=="post":
            channel(c,p.channel,u,True)
            if c.execute("SELECT count(*) FROM pn_posts WHERE channel=?",(p.channel,)).fetchone()[0]>=500: fail(409,"Post limit")
            id=new_id();c.execute("INSERT INTO pn_posts VALUES(?,?,?,?,?)",(id,p.channel,u,text_required(p.body),now()));return {"post":id}
        elif op=="comment":
            r=c.execute("SELECT channel FROM pn_posts WHERE id=?",(p.post,)).fetchone()
            if not r: fail(404,"Post not found")
            ch=channel(c,r[0],u)
            if blocked(c,ch["owner"],u): fail(403,"Interaction blocked")
            if c.execute("SELECT count(*) FROM pn_comments WHERE post=?",(p.post,)).fetchone()[0]>=500: fail(409,"Comment limit")
            c.execute("INSERT INTO pn_comments VALUES(?,?,?,?,?)",(new_id(),p.post,u,text_required(p.body),now()))
        elif op=="message":
            if p.target==u: fail(422,"Choose another user")
            active(c,p.target);other=account(c,p.target)["settings"]
            if not other["allow_messages"] or blocked(c,u,p.target): fail(403,"Recipient has not enabled PowerNFT messages")
            if c.execute("SELECT count(*) FROM pn_messages WHERE sender=? AND created>?",(u,now()-60)).fetchone()[0]>=10: fail(429,"Message rate limit")
            change(c,u,"stars",-1,"message",str(p.target))
            c.execute("INSERT INTO pn_messages VALUES(?,?,?,?,?)",(new_id(),u,p.target,text_required(p.body),now()))
        elif op in ("block","unblock"):
            if p.target==u or p.target<=0: fail(422,"Choose another user")
            if op=="block": c.execute("INSERT OR IGNORE INTO pn_blocks VALUES(?,?)",(u,p.target))
            else: c.execute("DELETE FROM pn_blocks WHERE owner=? AND target=?",(u,p.target))
        elif op in ("ban","unban"):
            if not is_admin(u) or p.target<=0 or is_admin(p.target): fail(403,"Admin only; cannot suspend admins")
            if op=="ban":
                c.execute("INSERT INTO pn_bans VALUES(?,?,?,?) ON CONFLICT(uid) DO UPDATE SET admin=excluded.admin,reason=excluded.reason,created=excluded.created",(p.target,u,p.body[:280],now()))
                c.execute("DELETE FROM pn_listings WHERE seller=?",(p.target,))
                c.execute("UPDATE pn_offers SET state='cancelled' WHERE state='open' AND (buyer=? OR seller=?)",(p.target,p.target))
            else: c.execute("DELETE FROM pn_bans WHERE uid=?",(p.target,))
            c.execute("INSERT INTO pn_admin_audit(admin,target,action,reason,created) VALUES(?,?,?,?,?)",(u,p.target,op,p.body[:280],now()))
        else: fail(422,"Unknown operation")
        return {}

    @app.get("/studio")
    def studio_page():
        return FileResponse(Path(__file__).with_name("studio.html"),media_type="text/html",headers={
            "Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
            "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"})
    @app.get("/studio.js")
    def studio_js(): return FileResponse(Path(__file__).with_name("studio.js"),media_type="application/javascript",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    @app.get("/studio.css")
    def studio_css(): return FileResponse(Path(__file__).with_name("studio.css"),media_type="text/css",headers={"Cache-Control":"no-store"})

    @app.get("/v2/studio")
    def state(authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            c.execute("BEGIN IMMEDIATE");active(c,u);ensure(c,u);return snapshot(c,u)

    @app.post("/v2/studio/action")
    def action(p:Action,authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            c.execute("BEGIN IMMEDIATE");active(c,u);ensure(c,u)
            prev=c.execute("SELECT result FROM pn_ops WHERE uid=? AND nonce=?",(u,p.nonce)).fetchone()
            if prev: return json.loads(prev[0])
            if c.execute("SELECT count(*) FROM pn_ops WHERE uid=? AND created>?",(u,now()-60)).fetchone()[0]>=60: fail(429,"Rate limit")
            result={"ok":True,**perform(c,u,p)}
            c.execute("INSERT INTO pn_ops VALUES(?,?,?,?)",(u,p.nonce,dump(result),now()))
            return result

    @app.get("/v2/studio/profile/{target}")
    def public_profile(target:int,authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            active(c,u);active(c,target)
            a=account(c,target)["settings"]
            if u!=target and (not a["public"] or blocked(c,u,target)): fail(404,"Private PowerNFT profile")
            ids=c.execute("SELECT id FROM pn_items WHERE owner=? AND hidden=0 ORDER BY pinned DESC,created DESC LIMIT 200",(target,)).fetchall()
            return {"uid":target,"settings":a if u==target else {k:a[k] for k in ("alias","premium","emoji","reaction","rating","contour","status")},"items":[item(c,x[0]) for x in ids],"kind":"powernft_demo"}

    @app.get("/v2/studio/channels")
    def channels(authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            active(c,u)
            rows=c.execute("SELECT ch.id FROM pn_channels ch LEFT JOIN pn_bans b ON b.uid=ch.owner WHERE (ch.public=1 OR ch.owner=?) AND b.uid IS NULL ORDER BY ch.updated DESC LIMIT 100",(u,)).fetchall()
            return {"channels":[channel(c,x[0],u) for x in rows]}

    @app.get("/v2/studio/channel/{id}")
    def channel_detail(id:str,authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            active(c,u);ch=channel(c,id,u)
            posts=c.execute("SELECT id,author,body,created FROM pn_posts WHERE channel=? ORDER BY created DESC LIMIT 100",(id,)).fetchall()
            return dict(ch,posts=[dict(zip(("id","author","body","created"),x),comments=[dict(zip(("id","author","body","created"),y)) for y in c.execute("SELECT id,author,body,created FROM pn_comments WHERE post=? ORDER BY created DESC LIMIT 50",(x[0],))]) for x in posts])

    @app.get("/v2/studio/messages")
    def messages(authorization:str|None=Header(default=None)):
        u=user(authorization)
        with db() as c:
            active(c,u)
            rows=c.execute("SELECT id,sender,recipient,body,created FROM pn_messages WHERE sender=? OR recipient=? ORDER BY created DESC LIMIT 100",(u,u)).fetchall()
            return {"messages":[dict(zip(("id","sender","recipient","body","created"),x)) for x in rows],"blocked":[x[0] for x in c.execute("SELECT target FROM pn_blocks WHERE owner=?",(u,))]}

    @app.get("/v2/studio/admin")
    def admin(authorization:str|None=Header(default=None)):
        u=user(authorization)
        if not is_admin(u): fail(403,"Admin only")
        with db() as c:
            return {"users":[{"uid":x[0],"banned":bool(x[1])} for x in c.execute("SELECT a.uid,b.uid FROM pn_accounts a LEFT JOIN pn_bans b ON a.uid=b.uid ORDER BY a.uid LIMIT 200")],"bans":[dict(zip(("uid","reason","created"),x)) for x in c.execute("SELECT uid,reason,created FROM pn_bans ORDER BY created DESC LIMIT 200")]}
    def public_summary(uid):
        with db() as c:
            if banned(c,uid): return {}
            row=c.execute("SELECT settings FROM pn_accounts WHERE uid=?",(uid,)).fetchone()
            if not row: return {}
            a=json.loads(row[0])
            if not a.get("public"): return {}
            items=[item(c,x[0]) for x in c.execute("SELECT id FROM pn_items WHERE owner=? AND hidden=0 ORDER BY (id=?) DESC,pinned DESC,created DESC LIMIT 30",(uid,a.get("status",""))) ]
            status=next((x["design"] for x in items if x["id"]==a.get("status")),None)
            return {"designs":[x["design"] for x in items],"status":status,"alias":a.get("alias",""),"premium":a.get("premium",False),"rating":a.get("rating",0),"contour":a.get("contour","none")}
    def is_banned(uid):
        with db() as c: return banned(c,uid)
    return {"is_banned":is_banned,"public_summary":public_summary,"Action":Action,"state":state,"action":action,"public_profile":public_profile,"channel_detail":channel_detail,"messages":messages,"admin":admin}
