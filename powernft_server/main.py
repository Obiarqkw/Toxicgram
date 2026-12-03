import os, sqlite3, hashlib, hmac, time, json, re, secrets
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request, Header
from pydantic import BaseModel, Field, ConfigDict
from typing import Annotated
app=FastAPI(title="PowerNFT API",docs_url=None,redoc_url=None)
DB=os.getenv("POWER_NFT_DB","/data/powernft.sqlite3")
os.makedirs(os.path.dirname(DB),exist_ok=True)
@contextmanager
def db():
    c=sqlite3.connect(DB,timeout=10)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        with c: yield c
    finally: c.close()
with db() as c:
    c.execute("CREATE TABLE IF NOT EXISTS profiles(uid INTEGER PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, uid INTEGER NOT NULL, expires INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS used_login(digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
class Login(BaseModel):
    model_config=ConfigDict(extra="forbid")
    id:int=Field(gt=0,lt=2**53)
    auth_date:int
    hash:str=Field(pattern=r"^[a-fA-F0-9]{64}$")
    first_name:str=Field(max_length=128)
    last_name:str|None=Field(default=None,max_length=128)
    username:str|None=Field(default=None,max_length=128)
    photo_url:str|None=Field(default=None,max_length=2048)
class Profile(BaseModel):
    model_config=ConfigDict(extra="forbid")
    visible:bool=False
    slugs:list[Annotated[str,Field(pattern=r"^[A-Za-z0-9]{2,64}-[0-9]{1,12}$")]]=Field(default_factory=list,max_length=100)
    alias:str=Field(default="",max_length=40)
def token_digest(s): return hashlib.sha256(s.encode()).hexdigest()
def user(auth):
    if not auth or not auth.startswith("Bearer ") or len(auth)>180: raise HTTPException(401,"Authentication required")
    with db() as c:
        row=c.execute("SELECT uid FROM sessions WHERE digest=? AND expires>?",(token_digest(auth[7:]),int(time.time()))).fetchone()
    if not row: raise HTTPException(401,"Session expired")
    return row[0]
@app.get("/health")
def health(): return {"ok":True,"telegram_login_configured":bool(os.getenv("TELEGRAM_LOGIN_BOT_TOKEN"))}
@app.post("/v1/login")
def login(p:Login):
    secret=os.getenv("TELEGRAM_LOGIN_BOT_TOKEN")
    if not secret: raise HTTPException(503,"Telegram verification not configured")
    now=int(time.time())
    if not 0<=now-p.auth_date<=300: raise HTTPException(401,"Expired proof")
    fields=p.model_dump(exclude_none=True,exclude={"hash"})
    check="\n".join(f"{k}={v}" for k,v in sorted(fields.items()))
    expected=hmac.new(hashlib.sha256(secret.encode()).digest(),check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,p.hash.lower()): raise HTTPException(401,"Invalid proof")
    token=secrets.token_urlsafe(32)
    with db() as c:
        c.execute("DELETE FROM used_login WHERE expires<?",(now,))
        c.execute("DELETE FROM sessions WHERE expires<?",(now,))
        try: c.execute("INSERT INTO used_login VALUES(?,?)",(expected,now+300))
        except sqlite3.IntegrityError: raise HTTPException(409,"Proof already used")
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(token_digest(token),p.id,now+30*86400))
    return {"token":token,"id":p.id}
@app.put("/v1/me")
def publish(p:Profile,authorization:str|None=Header(default=None)):
    uid=user(authorization)
    body=p.model_dump()
    body["slugs"]=list(dict.fromkeys(body["slugs"]))
    with db() as c:
        c.execute("INSERT INTO profiles VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET body=excluded.body,updated=excluded.updated",(uid,json.dumps(body,ensure_ascii=False),int(time.time())))
    return {"ok":True}
@app.delete("/v1/me")
def remove(authorization:str|None=Header(default=None)):
    uid=user(authorization)
    with db() as c: c.execute("DELETE FROM profiles WHERE uid=?",(uid,))
    return {"ok":True}
@app.get("/v1/profiles/{uid}")
def profile(uid:int):
    with db() as c: row=c.execute("SELECT body,updated FROM profiles WHERE uid=?",(uid,)).fetchone()
    if not row: raise HTTPException(404,"No public collection")
    p=json.loads(row[0])
    if not p["visible"]: raise HTTPException(404,"No public collection")
    return {"id":uid,"alias":p["alias"],"slugs":p["slugs"],"updated":row[1],"kind":"local_preview_not_owned_assets"}

@app.get("/v1/me")
def identity(authorization:str|None=Header(default=None)):
    return {"id":user(authorization)}
@app.get("/login",response_class=__import__("fastapi.responses",fromlist=["HTMLResponse"]).HTMLResponse)
def login_page():
    bot=os.getenv("TELEGRAM_LOGIN_BOT_USERNAME","")
    if not re.fullmatch(r"[A-Za-z0-9_]{5,32}",bot) or not os.getenv("TELEGRAM_LOGIN_BOT_TOKEN"):
        raise HTTPException(503,"PowerNFT Telegram Login is not configured")
    return """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PowerNFT</title><body style="font:16px system-ui;max-width:560px;margin:40px auto;padding:20px"><h1>PowerNFT</h1><p>Confirm your Telegram identity using the official Telegram widget. Only your public collection is shared. Never enter Telegram passwords or login codes on this site.</p><script>async function onTelegramAuth(u){try{let r=await fetch('/v1/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(u)});if(!r.ok)throw Error('Verification failed');let d=await r.json();document.getElementById('token').value=d.token;document.getElementById('status').textContent='Copy this PowerNFT token into your own app. Do not share it.'}catch(e){document.getElementById('status').textContent='Verification failed; retry.'}}</script><script async src="https://telegram.org/js/telegram-widget.js?22" data-telegram-login="BOT_NAME" data-size="large" data-onauth="onTelegramAuth(user)"></script><p id="status"></p><input id="token" readonly style="width:100%" autocomplete="off"></body></html>""".replace("BOT_NAME",bot)
