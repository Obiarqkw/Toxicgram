import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
import server

class MessagingTest(unittest.TestCase):
    def test_collectible_number_login(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                n,code=server.issue(901)
                initial=client.post("/v1/auth/verify",json={"number":n,"code":code})
                self.assertEqual(initial.status_code,200)
                nft="+8880001234567"
                with server.db() as db:
                    db.execute("INSERT INTO used_phones VALUES (?)",(nft,))
                    db.execute("INSERT INTO collectible_numbers VALUES (?,?,?)",(nft,n,1))
                    db.execute("UPDATE phone_aliases SET phone=? WHERE number=?",(nft,n))
                    db.execute("UPDATE accounts SET issued=0 WHERE number=?",(n,))
                _,code=server.issue(901)
                direct=client.post("/v1/auth/verify",json={"number":nft,"code":code})
                self.assertEqual(direct.status_code,200)
                self.assertEqual(direct.json()["number"],n)
                self.assertEqual(direct.json()["phone"],nft)
                alias=server.collectible_login_alias(n)
                self.assertTrue(alias.startswith("+7000"))
                self.assertEqual(server.collectible_login_alias(n),alias)
                self.assertEqual(server.phone_for(n,"+7"),nft)
                with server.db() as db:
                    db.execute("UPDATE accounts SET issued=0 WHERE number=?",(n,))
                _,code=server.issue(901)
                wrong="000000" if code!="000000" else "111111"
                self.assertEqual(client.post("/v1/auth/verify",json={"number":alias,"code":wrong}).status_code,401)
                legacy=client.post("/v1/auth/verify",json={"number":alias,"code":code})
                self.assertEqual(legacy.status_code,200)
                self.assertEqual(legacy.json()["number"],n)
                self.assertEqual(legacy.json()["phone"],nft)
                self.assertEqual(client.post("/v1/auth/verify",json={"number":alias,"code":code}).status_code,401)
                h={"Authorization":"Bearer "+legacy.json()["access_token"]}
                self.assertEqual(client.get("/v1/me",headers=h).json()["phone"],nft)
                self.assertEqual(client.get("/v1/users/"+alias,headers=h).status_code,404)

    def test_jester_hat_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                n,code=server.issue(917)
                login=client.post("/v1/auth/verify",json={"number":n,"code":code})
                self.assertEqual(login.status_code,200)
                h={"Authorization":"Bearer "+login.json()["access_token"]}
                preview=client.get("/v1/gifts/upgrade-preview/jester-hat",headers=h)
                self.assertEqual(preview.status_code,200,preview.text)
                spec=preview.json()
                self.assertEqual((len(spec["models"]),len(spec["backdrops"]),len(spec["symbols"])),(100,60,146))
                self.assertEqual(spec["price"],220)
                for key in ("models","backdrops","symbols"):
                    self.assertEqual(sum(x["permille"] for x in spec[key]),1000)
                self.assertTrue(all(x["id"]>=1000 for x in spec["backdrops"]))
                self.assertTrue(all(x["id"]>=10000 and x["source_blob"] for x in spec["symbols"]))
                self.assertTrue(all(x["source_blob"] for x in spec["backdrops"]))
                for asset in (spec["models"][0]["asset"],spec["symbols"][0]["asset"]):
                    self.assertEqual(client.get("/v1/gift-art/"+asset).status_code,200)
                self.assertEqual(client.post("/v1/gifts",headers=h,json={"recipient":n,"kind":"jester-hat"}).status_code,200)
                received=client.get("/v1/gifts",headers=h).json()["received"]
                gid=next(x["id"] for x in received if x["kind"]=="jester-hat")
                upgraded=client.post(f"/v1/gifts/{gid}/upgrade",headers=h,json={"expected_price":220})
                self.assertEqual(upgraded.status_code,200,upgraded.text)
                data=upgraded.json()
                self.assertEqual(data["balance"],340)
                for field,pool in (("model","models"),("backdrop","backdrops"),("symbol","symbols")):
                    self.assertIn(data["collectible"][field],spec[pool])
                self.assertEqual(client.post(f"/v1/gifts/{gid}/upgrade",headers=h,json={"expected_price":220}).json(),data)

    def test_collectible_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def login(tid):
                    n,code=server.issue(tid)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(res.status_code,200)
                    return n,{"Authorization":"Bearer "+res.json()["access_token"]}
                n,h=login(851);other,ho=login(852)
                catalog=client.get("/v1/gifts?dynamic=true",headers=h).json()["catalog"]
                for kind in ("tecno-charger","ai-hoshino"):
                    item=next(x for x in catalog if x["kind"]==kind)
                    self.assertEqual(item["upgrade_enabled"],0)
                    self.assertEqual(item["upgrade_price"],0)
                    self.assertEqual(client.get("/v1/gifts/upgrade-preview/"+kind,headers=h).status_code,400)
                self.assertEqual(client.post("/v1/gifts",headers=h,json={"recipient":n,"kind":"plush-pepe"}).status_code,200)
                received=client.get("/v1/gifts",headers=h).json()
                gid=received["received"][0]["id"]
                path=f"/v1/gifts/{gid}/upgrade"
                quote=client.get(path,headers=h).json()
                self.assertEqual(quote["price"],250)
                self.assertEqual(len(quote["models"]),23)
                self.assertEqual(len(quote["backdrops"]),16)
                self.assertEqual(len(quote["symbols"]),14)
                self.assertEqual(sum(x["permille"] for x in quote["backdrops"]),1000)
                self.assertEqual(sum(x["permille"] for x in quote["symbols"]),1000)
                self.assertEqual(len({x["asset"] for x in quote["symbols"]}),14)
                for kind in server.UPGRADE_MODEL_KINDS:
                    preview=client.get("/v1/gifts/upgrade-preview/"+kind,headers=h)
                    self.assertEqual(preview.status_code,200,(kind,preview.text))
                    self.assertEqual(sum(x["permille"] for x in preview.json()["models"]),1000)
                self.assertNotIn("Imposter",{x["name"] for x in quote["models"]})
                self.assertEqual(sum(x["permille"] for x in quote["models"]),1000)
                self.assertEqual(len({x["document_index"] for x in quote["models"]}),23)
                for model in quote["models"]:
                    self.assertEqual(client.get("/v1/gift-art/"+model["asset"]).status_code,200)
                for symbol in quote["symbols"]:
                    self.assertEqual(client.get("/v1/gift-art/"+symbol["asset"]).status_code,200)
                self.assertEqual(client.post(path,headers=ho,json={"expected_price":250}).status_code,404)
                self.assertEqual(client.post(path,headers=h,json={"expected_price":1}).status_code,412)
                res=client.post(path,headers=h,json={"expected_price":250})
                self.assertEqual(res.status_code,200,res.text)
                data=res.json();self.assertEqual(data["balance"],250)
                self.assertIn(data["collectible"]["model"],quote["models"])
                again=client.post(path,headers=h,json={"expected_price":250}).json()
                self.assertEqual(data,again)
                self.assertEqual(client.post(f"/v1/gifts/{gid}/sell",headers=h).status_code,400)
                server.init()
                after=client.get("/v1/users/"+n+"/gifts",headers=h).json()["received"][0]
                self.assertEqual(after["collectible"],data["collectible"])
                self.assertEqual(after["convert_stars"],0)
                self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],250)
                with server.db() as db:
                    combo=server.diverse_upgrade(db,n,"plush-pepe",quote)
                    for field,identifier in (("model","asset"),("backdrop","id"),("symbol","asset")):
                        self.assertNotEqual(combo[field][identifier],data["collectible"][field][identifier])

    def test_system_community_membership(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def login(tid):
                    n,code=server.issue(tid)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(res.status_code,200)
                    return n,{"Authorization":"Bearer "+res.json()["access_token"]}
                a,ha=login(801);b,hb=login(802)
                rid=server.COMMUNITY_ROOM
                room=next(x for x in client.get("/v1/rooms",headers=ha).json()["rooms"] if x["id"]==rid)
                self.assertTrue(room["system_community"])
                self.assertFalse(room["can_leave"])
                self.assertEqual(room["members"],2)
                self.assertEqual(client.post(f"/v1/rooms/{rid}/messages",headers=ha,json={"text":"hello community"}).status_code,200)
                self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hb).json()["messages"][-1]["text"],"hello community")
                self.assertEqual(client.delete(f"/v1/rooms/{rid}/membership",headers=hb).status_code,403)
                with server.db() as db:
                    db.execute("DELETE FROM room_members WHERE room_id=? AND number=?",(rid,b))
                # Existing sessions repair missing membership without a restart.
                sync=client.get("/v1/rooms/sync",headers=hb)
                self.assertEqual(sync.status_code,200,sync.text)
                self.assertEqual(next(x for x in sync.json()["rooms"] if x["id"]==rid)["members"],2)
                self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hb).json()["messages"][-1]["text"],"hello community")
                with server.db() as db:
                    db.execute("DELETE FROM room_members WHERE room_id=? AND number=?",(rid,b))
                    # Simulate previously registered accounts missing from the room.
                    for i in range(101):
                        number=f"TG-0000-{i:04d}"
                        db.execute("INSERT INTO registrations VALUES (?,?)",(number,1))
                server.init()
                server.init()
                room=next(x for x in client.get("/v1/rooms",headers=hb).json()["rooms"] if x["id"]==rid)
                self.assertEqual(room["members"],103)
                url="/v1/rooms/by-id/"+str(room["numeric_id"])
                roster=client.get(url,headers=hb)
                self.assertEqual(roster.status_code,200,roster.text)
                self.assertEqual(len(roster.json()["users"]),103)
                self.assertIsNone(roster.json()["next_offset"])
                first=client.get(url+"?limit=100",headers=hb).json()
                last=client.get(url+"?limit=100&offset=100",headers=hb).json()
                self.assertEqual(first["next_offset"],100)
                self.assertIsNone(last["next_offset"])
                self.assertEqual(len(first["users"])+len(last["users"]),103)
                self.assertFalse({x["number"] for x in first["users"]}&{x["number"] for x in last["users"]})
                self.assertEqual(client.get(f"/v1/rooms/{rid}/messages").status_code,401)

    def test_transfer_gifts_preserves_identity_and_notifies_both(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def account(tid):
                    n,code=server.issue(tid)
                    login=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(login.status_code,200)
                    return n,{"Authorization":"Bearer "+login.json()["access_token"]}
                a,ha=account(994)
                b,hb=account(995)
                c,hc=account(996)
                client.put("/v1/profile",headers=ha,json={"name":"Alice"})
                client.put("/v1/profile",headers=hb,json={"name":"Bob"})
                for kind in ("heart","jester-hat"):
                    purchase={"recipient":a,"kind":kind,"request_id":"purchase-"+kind}
                    self.assertEqual(client.post("/v1/gifts",headers=ha,json=purchase).status_code,200)
                    own=next(x for x in client.get("/v1/users/"+a+"/gifts",headers=ha).json()["received"] if x["kind"]==kind)
                    gid=own["id"]
                    if kind=="jester-hat":
                        result=client.post(f"/v1/gifts/{gid}/upgrade",headers=ha,json={"expected_price":220})
                        self.assertEqual(result.status_code,200,result.text)
                    own=next(x for x in client.get("/v1/users/"+a+"/gifts",headers=ha).json()["received"] if x["id"]==gid)
                    before=client.get("/v1/gifts",headers=ha).json()["balance"]
                    path=f"/v1/gifts/{gid}/transfer"
                    order={"recipient":b,"request_id":"transfer-order-"+kind,"expected_version":0}
                    self.assertEqual(client.post(path,headers=hc,json=order).status_code,404)
                    self.assertEqual(client.post(path,headers=ha,json=dict(order,recipient=a)).status_code,400)
                    r=client.post(path,headers=ha,json=order)
                    self.assertEqual(r.status_code,200,r.text)
                    self.assertEqual(client.post(path,headers=ha,json=order).json(),r.json())
                    self.assertEqual(client.post(path,headers=ha,json=dict(order,request_id="transfer-again-"+kind)).status_code,404)
                    self.assertEqual(client.get("/v1/gifts",headers=ha).json()["balance"],before)
                    self.assertEqual(client.post("/v1/gifts",headers=ha,json=purchase).status_code,200)
                    self.assertFalse(any(x["id"]==gid for x in client.get("/v1/users/"+a+"/gifts",headers=ha).json()["received"]))
                    received=next(x for x in client.get("/v1/users/"+b+"/gifts",headers=hb).json()["received"] if x["id"]==gid)
                    self.assertEqual(received["serial"],own["serial"])
                    self.assertEqual(received["num"],own["num"])
                    self.assertEqual(received["collectible"],own["collectible"])
                    self.assertEqual(received["sender"],a)
                    self.assertEqual(received["transfer_version"],1)
                    mid=r.json()["message_id"]
                    for viewer,headers,other,phrase in ((a,ha,b,"Вы передали"),(b,hb,a,"Alice передал")):
                        history=client.get("/v1/chats/"+other+"/messages",headers=headers).json()["messages"]
                        receipt=next(x for x in history if x["id"]==mid)
                        self.assertIn(phrase,receipt["text"])
                        self.assertIsNone(receipt["gift"])
                        self.assertEqual(receipt["gift_transfer"]["gift_id"],gid)
                        card=receipt["gift_transfer"]
                        if kind=="jester-hat":
                            self.assertEqual(card["collectible"],own["collectible"])
                            self.assertTrue(card["catalog_gift_id"].isdigit())
                            info=client.get("/v1/gifts/unique/"+own["collectible"]["slug"],headers=headers)
                            self.assertEqual(info.status_code,200,info.text)
                            self.assertEqual(info.json()["owner"]["number"],b)
                            self.assertEqual(info.json()["collectible"],own["collectible"])
                            self.assertEqual(client.get("/v1/gifts/unique/"+own["collectible"]["slug"],headers=hc).status_code,404)
                        else:
                            self.assertNotIn("collectible",card)
                        sync=client.get("/v1/sync?after="+str(mid-1),headers=headers).json()["messages"]
                        self.assertIn(mid,[x["id"] for x in sync])
                    self.assertEqual(client.put(f"/v1/messages/{mid}",headers=ha,json={"text":"forged"}).status_code,400)
                    self.assertEqual(client.delete(f"/v1/messages/{mid}?everyone=true",headers=ha).status_code,400)
                    self.assertEqual(client.post(path,headers=hb,json={"recipient":a,"request_id":"return-order-"+kind,"expected_version":0}).status_code,409)
                    self.assertEqual(client.post(path,headers=hb,json={"recipient":a,"request_id":"return-order-"+kind,"expected_version":1}).status_code,200)
                    self.assertEqual(client.post(path,headers=ha,json=order).json(),r.json())
                    self.assertTrue(any(x["id"]==gid for x in client.get("/v1/users/"+a+"/gifts",headers=ha).json()["received"]))

    def test_christmas_bear_catalog(self):
        import gzip,json
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                n,code=server.issue(993)
                login=client.post("/v1/auth/verify",json={"number":n,"code":code})
                h={"Authorization":"Bearer "+login.json()["access_token"]}
                catalog=client.get("/v1/gifts?dynamic=true",headers=h).json()["catalog"]
                bear=next(x for x in catalog if x["kind"]=="christmas-bear")
                self.assertEqual(bear["price"],50)
                self.assertEqual(bear["upgrade_enabled"],0)
                artwork=client.get("/v1/gift-art/"+bear["asset"])
                self.assertEqual(artwork.status_code,200)
                model=json.loads(gzip.decompress(artwork.content))
                self.assertEqual((model["w"],model["h"],model["op"]),(512,512,30))
                self.assertEqual(model["fr"],30)
                self.assertEqual(len(model["layers"]),1)
                self.assertEqual(len(model["layers"][0]["shapes"]),63)
                def animated(value):
                    if isinstance(value,dict):
                        return value.get("a")==1 or any(animated(v) for v in value.values())
                    if isinstance(value,list):return any(animated(v) for v in value)
                    return False
                self.assertFalse(animated(model))
                self.assertLess(len(artwork.content),256*1024)
                result=client.post("/v1/gifts",headers=h,json={"recipient":n,"kind":"christmas-bear"})
                self.assertEqual(result.status_code,200,result.text)
                self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],950)

    def test_official_channel_and_activity_rewards(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            old_key=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-production-12345"
            try:
                with TestClient(server.app) as client:
                    n,code=server.issue(991)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(res.status_code,200)
                    h={"Authorization":"Bearer "+res.json()["access_token"]}
                    admin={"Authorization":"Bearer "+server.ADMIN_KEY}
                    pending,_=server.issue(992)
                    rooms=client.get("/v1/rooms",headers=h).json()["rooms"]
                    channel=next(x for x in rooms if x["id"]==server.OFFICIAL_ROOM)
                    self.assertEqual(channel["members"],2)
                    self.assertEqual(channel["kind"],"channel")
                    self.assertEqual(client.post(f"/v1/rooms/{server.OFFICIAL_ROOM}/messages",headers=h,json={"text":"forbidden"}).status_code,403)
                    data={"text":"News","request_id":"official-test-post-1"}
                    self.assertEqual(client.post("/v1/admin/official/posts",headers=h,json=data).status_code,401)
                    first=client.post("/v1/admin/official/posts",headers=admin,json=data)
                    self.assertEqual(first.status_code,200,first.text)
                    self.assertEqual(first.json(),client.post("/v1/admin/official/posts",headers=admin,json=data).json())
                    self.assertEqual(client.get(f"/v1/rooms/{server.OFFICIAL_ROOM}/messages",headers=h).json()["messages"][-1]["text"],"News")
                    self.assertEqual(client.put("/v1/rewards",headers=h,json={"enabled":True}).status_code,200)
                    now=int(server.time.time())
                    with server.db() as db:
                        db.execute("INSERT OR REPLACE INTO activity_reward_days VALUES (?,?,?,?,?)",(n,now//86400,600,now,0))
                    self.assertEqual(client.post("/v1/rewards/claim",headers=h).json()["credited"],250)
                    self.assertEqual(client.post("/v1/rewards/claim",headers=h).json()["credited"],0)
                    self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],1250)
                    self.assertEqual(client.put("/v1/admin/official/owner",headers=admin,json={"number":n}).status_code,200)
                    self.assertEqual(client.post(f"/v1/rooms/{server.OFFICIAL_ROOM}/messages",headers=h,json={"text":"Owner"}).status_code,200)
            finally:
                server.ADMIN_KEY=old_key

    def test_private_messages_and_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB = str(Path(temp) / "test.sqlite3")
            server.PEPPER = "test-only-key-not-for-deployment-0000000"
            server.TOKEN = ""
            with TestClient(server.app) as client:
                def account(tid):
                    n,code=server.issue(tid)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(res.status_code,200)
                    return n,{"Authorization":"Bearer "+res.json()["access_token"]}
                a,ha=account(1); b,hb=account(2); c,hc=account(3)
                self.assertEqual(client.get("/v1/chats").status_code,401)
                sent=client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"hello"})
                self.assertEqual(sent.status_code,200); mid=sent.json()["id"]
                self.assertEqual(client.get("/v1/chats",headers=hb).json()["chats"][0]["unread"],1)
                self.assertEqual(client.get("/v1/chats/"+a+"/messages",headers=hc).json()["messages"],[])
                self.assertEqual(client.put(f"/v1/messages/{mid}",headers=hc,json={"text":"bad"}).status_code,404)
                self.assertEqual(client.put(f"/v1/messages/{mid}",headers=hb,json={"text":"bad"}).status_code,403)
                self.assertEqual(client.put(f"/v1/messages/{mid}",headers=ha,json={"text":"edited"}).status_code,200)
                history=client.get("/v1/chats/"+a+"/messages",headers=hb).json()["messages"]
                self.assertEqual(history[0]["text"],"edited");self.assertGreater(history[0]["edited"],0)
                self.assertEqual(client.put("/v1/chats/"+a+"/read",headers=hb,json={"last_id":mid}).status_code,200)
                self.assertEqual(client.get("/v1/chats",headers=hb).json()["chats"][0]["unread"],0)
                self.assertEqual(client.put("/v1/chats/"+a+"/settings",headers=hb,json={"pinned":True,"archived":True}).status_code,200)
                self.assertEqual(client.get("/v1/chats",headers=hb).json()["chats"][0]["archived"],1)
                self.assertEqual(client.get("/v1/chats",headers=ha).json()["chats"][0]["archived"],0)
                self.assertEqual(client.delete(f"/v1/messages/{mid}?everyone=true",headers=hb).status_code,403)
                self.assertEqual(client.delete(f"/v1/messages/{mid}",headers=hb).status_code,200)
                self.assertEqual(client.get("/v1/chats/"+a+"/messages",headers=hb).json()["messages"],[])
                self.assertEqual(len(client.get("/v1/chats/"+b+"/messages",headers=ha).json()["messages"]),1)
                self.assertEqual(client.delete(f"/v1/messages/{mid}?everyone=true",headers=ha).status_code,200)
                self.assertEqual(client.get("/v1/chats/"+b+"/messages",headers=ha).json()["messages"],[])
                self.assertEqual(client.post("/v1/messages",headers=ha,json={"recipient":a,"text":"note"}).status_code,200)
                self.assertEqual(client.get("/v1/chats",headers=ha).json()["chats"][0]["unread"],0)

    def test_phone_profiles_rooms_and_reactions(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3");server.PEPPER="test-only-key-not-for-deployment-0000000";server.TOKEN=""
            with TestClient(server.app) as client:
                def register(tid,prefix):
                    n,code=server.issue(tid)
                    phone=server.phone_for(n,prefix)
                    result=client.post("/v1/auth/verify",json={"number":phone,"code":code})
                    self.assertEqual(result.status_code,200)
                    self.assertEqual(result.json()["number"],n)
                    self.assertEqual(result.json()["phone"],phone)
                    return n,phone,{"Authorization":"Bearer "+result.json()["access_token"]}
                a,pa,ha=register(11,"+7");b,pb,hb=register(12,"+1");c,pc,hc=register(13,"+388")
                self.assertTrue(pa.startswith("+7000"));self.assertTrue(pb.startswith("+1000"));self.assertTrue(pc.startswith("+388000"))
                self.assertEqual(client.put("/v1/profile",headers=ha,json={"name":"Alice","username":"alice_test","bio":"Hello"}).status_code,200)
                self.assertEqual(client.get("/v1/users/@alice_test",headers=hb).json()["number"],a)
                self.assertEqual(client.put("/v1/profile",headers=hb,json={"name":"Bob","username":"ALICE_TEST"}).status_code,409)
                new=server.phone_for(a,"+388")
                self.assertNotEqual(pa,new)
                self.assertEqual(client.get("/v1/users/"+pa,headers=hb).status_code,404)
                self.assertEqual(client.get("/v1/users/"+new,headers=hb).json()["number"],a)
                mid=client.post("/v1/messages",headers=ha,json={"recipient":pb,"text":"hello"}).json()["id"]
                self.assertEqual(client.put(f"/v1/messages/{mid}/reaction",headers=hc,json={"emoji":"👍"}).status_code,404)
                self.assertEqual(client.put(f"/v1/messages/{mid}/reaction",headers=hb,json={"emoji":"👍"}).status_code,200)
                self.assertEqual(client.get("/v1/chats/"+b+"/messages",headers=ha).json()["messages"][0]["reactions"][0]["count"],1)
                self.assertEqual(client.put("/v1/users/"+a+"/block",headers=hb,json={"blocked":True}).status_code,200)
                self.assertEqual(client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"blocked"}).status_code,403)
                self.assertEqual(client.put("/v1/users/"+a+"/block",headers=hb,json={"blocked":False}).status_code,200)
                for kind in ("group","channel"):
                    rid=client.post("/v1/rooms",headers=ha,json={"kind":kind,"title":"Test "+kind}).json()["id"]
                    self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hc).status_code,404)
                    self.assertEqual(client.post(f"/v1/rooms/{rid}/invite",headers=ha,json={"number":pb}).status_code,200)
                    self.assertEqual(client.post(f"/v1/rooms/{rid}/invite",headers=hb,json={"number":pc}).status_code,403)
                    self.assertEqual(client.post(f"/v1/rooms/{rid}/messages",headers=ha,json={"text":"owner post"}).status_code,200)
                    self.assertEqual(client.post(f"/v1/rooms/{rid}/messages",headers=hb,json={"text":"member post"}).status_code,200 if kind=="group" else 403)
                    self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hb).status_code,200)
                    image=b"\xff\xd8\xff"+b"test photo"
                    upload=client.post(f"/v1/rooms/{rid}/attachments",headers=ha,params={"kind":"photo","name":"test.jpg","request_id":"123" if kind=="group" else "124"},content=image)
                    self.assertEqual(upload.status_code,200)
                    asset=upload.json()["attachment"]
                    self.assertEqual(client.get("/v1/media/"+asset,headers=hb).content,image)
                    self.assertEqual(client.get("/v1/media/"+asset,headers=hc).status_code,404)
                    self.assertEqual(client.post(f"/v1/rooms/{rid}/attachments",headers=ha,params={"kind":"photo","name":"test.jpg","request_id":"123" if kind=="group" else "124"},content=image).json()["id"],upload.json()["id"])
                    self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hb).json()["messages"][-1]["attachment"]["kind"],"photo")

                    sync=client.get("/v1/rooms/sync",headers=hb).json()
                    self.assertIn(rid,{room["id"] for room in sync["rooms"]})
                    self.assertIn("owner post",[m["text"] for m in sync["messages"] if m["room_id"]==rid])
                    self.assertEqual(client.get("/v1/rooms/sync?after="+str(sync["cursor"]),headers=hb).json()["messages"],[])
                    self.assertNotIn(rid,{room["id"] for room in client.get("/v1/rooms/sync",headers=hc).json()["rooms"]})
                    self.assertEqual(client.delete(f"/v1/rooms/{rid}/membership",headers=hb).status_code,200)
                    self.assertEqual(client.get(f"/v1/rooms/{rid}/messages",headers=hb).status_code,404)
                    self.assertNotIn(rid,{m["room_id"] for m in client.get("/v1/rooms/sync",headers=hb).json()["messages"]})


    def test_attachments_gifts_stories(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3");server.PEPPER="test-only-key-not-for-deployment-0000000";server.TOKEN=""
            with TestClient(server.app) as client:
                def register(tid):
                    n,code=server.issue(tid)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    return n,{"Authorization":"Bearer "+res.json()["access_token"]}
                a,ha=register(21);b,hb=register(22);c,hc=register(23)
                raw=b"hello attachment"
                res=client.post("/v1/attachments",params={"recipient":b,"name":"note.txt"},headers=ha,content=raw)
                self.assertEqual(res.status_code,200);mid=res.json()["id"];aid=res.json()["attachment"]
                self.assertEqual(client.get("/v1/media/"+aid,headers=hb).content,raw)
                self.assertEqual(client.get("/v1/media/"+aid,headers=hc).status_code,404)
                self.assertEqual(client.get("/v1/media/"+aid).status_code,401)
                self.assertEqual(client.get("/v1/chats/"+a+"/messages",headers=hb).json()["messages"][0]["attachment"]["id"],aid)
                self.assertEqual(client.delete(f"/v1/messages/{mid}",headers=hb).status_code,200)
                self.assertEqual(client.get("/v1/media/"+aid,headers=hb).status_code,404)
                self.assertEqual(client.get("/v1/media/"+aid,headers=ha).status_code,200)
                self.assertEqual(client.delete(f"/v1/messages/{mid}?everyone=true",headers=ha).status_code,200)
                self.assertEqual(client.get("/v1/media/"+aid,headers=ha).status_code,404)
                self.assertEqual(client.put("/v1/avatar",headers=ha,content=raw).status_code,400)
                self.assertEqual(client.get("/v1/gifts",headers=ha).json()["balance"],1000)
                res=client.post("/v1/gifts",headers=ha,json={"recipient":b,"kind":"heart"})
                self.assertEqual(res.status_code,200)
                self.assertEqual(client.get("/v1/gifts",headers=ha).json()["balance"],950)
                self.assertEqual(client.get("/v1/gifts",headers=hb).json()["received"][0]["serial"],res.json()["serial"])
                order={"recipient":b,"kind":"cake","request_id":"test-order-1","anonymous":True,"message":"Hello"}
                first=client.post("/v1/gifts",headers=ha,json=order)
                second=client.post("/v1/gifts",headers=ha,json=order)
                self.assertEqual(first.status_code,200)
                self.assertEqual(first.json(),second.json())
                self.assertEqual(client.get("/v1/gifts",headers=ha).json()["balance"],830)
                chat=client.get("/v1/chats/"+a+"/messages",headers=hb).json()["messages"]
                self.assertEqual(len(chat),1)
                self.assertIn("🎁",chat[0]["text"])
                anonymous=client.get("/v1/chats/"+b+"/messages",headers=hb).json()["messages"]
                self.assertEqual(len(anonymous),1)
                self.assertIn("анонимный",anonymous[0]["text"])
                self.assertIn("Hello",anonymous[0]["text"])
                self_order={"recipient":a,"kind":"heart","request_id":"self-purchase"}
                self.assertEqual(client.post("/v1/gifts",headers=ha,json=self_order).status_code,200)
                self.assertEqual(client.post("/v1/gifts",headers=ha,json=self_order).status_code,200)
                receipts=client.get("/v1/chats/"+a+"/messages",headers=ha).json()["messages"]
                self.assertEqual(sum("приобрели" in m["text"] for m in receipts),1)

                own=client.get("/v1/users/"+b+"/gifts",headers=hb).json()["received"]
                self.assertEqual(len(own),2)
                self.assertNotIn("sender",own[0])
                gid=own[0]["id"]
                self.assertEqual(client.get("/v1/users/"+b+"/gifts",headers=hc).json()["received"],[])
                self.assertEqual(client.put(f"/v1/gifts/{gid}/visibility",headers=hc,json={"visible":True}).status_code,404)
                self.assertEqual(client.put(f"/v1/gifts/{gid}/visibility",headers=hb,json={"visible":True}).status_code,200)
                public=client.get("/v1/users/"+b+"/gifts",headers=hc).json()["received"]
                self.assertEqual(len(public),1)
                self.assertNotIn("sender",public[0])
                self.assertEqual(public[0]["serial"],first.json()["serial"])
                client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"hi"})
                sid=client.post("/v1/stories",headers=ha,json={"text":"story"}).json()["id"]
                self.assertEqual(len(client.get("/v1/stories",headers=hb).json()["stories"]),1)
                self.assertEqual(client.get("/v1/stories",headers=hc).json()["stories"],[])
                photo=client.post("/v1/attachments",headers=ha,params={"recipient":c,"kind":"photo","name":"pic.jpg","caption":"Photo"},content=b"\xff\xd8\xfftest")
                self.assertEqual(photo.status_code,200)
                self.assertEqual(client.get("/v1/media/"+photo.json()["attachment"],headers=hc).status_code,200)
                self.assertEqual(client.delete(f"/v1/stories/{sid}",headers=hb).status_code,404)
                self.assertEqual(client.delete(f"/v1/stories/{sid}",headers=ha).status_code,200)
                self.assertEqual(client.get("/v1/stories",headers=hb).json()["stories"],[])

    def test_admin_catalog_and_limited_gift(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            previous=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-deployment-000000000"
            admin={"Authorization":"Bearer "+server.ADMIN_KEY}
            try:
                with TestClient(server.app) as client:
                    self.assertEqual(client.get("/admin").status_code,200)
                    self.assertEqual(client.get("/v1/admin/catalog").status_code,401)
                    n,code=server.issue(91)
                    h={"Authorization":"Bearer "+client.post("/v1/auth/verify",json={"number":n,"code":code}).json()["access_token"]}
                    self.assertEqual(client.get("/v1/admin/catalog",headers=h).status_code,401)
                    data=client.get("/v1/admin/catalog",headers=admin).json()
                    memorial=next(g for g in data["catalog"] if g["kind"]=="bananchik")
                    self.assertEqual((memorial["name"],memorial["price"],memorial["active"]),("Бананчик",15,0))
                    self.assertEqual(client.get("/v1/gift-art/"+memorial["asset"]).status_code,200)
                    self.assertEqual(client.post("/v1/gifts",headers=h,json={"recipient":n,"kind":"bananchik"}).status_code,400)
                    extra_path=server.Path(server.__file__).with_name("extra_gifts.json")
                    if extra_path.exists():
                        import json as json_extra
                        expanded=json_extra.loads(extra_path.read_text())
                        self.assertEqual(len(expanded),80)
                        catalog={g["kind"]:g for g in data["catalog"]}
                        for kind,entry in expanded.items():
                            self.assertEqual(catalog[kind]["price"],entry["catalog"]["price"])
                            self.assertEqual(catalog[kind]["active"],1)
                            self.assertEqual(client.get("/v1/gift-art/"+catalog[kind]["asset"]).status_code,200)
                    pepe=next(g for g in data["catalog"] if g["kind"]=="plush-pepe")
                    self.assertEqual((pepe["price"],pepe["supply"],pepe["rarity"],pepe["upgrade_enabled"],pepe["active"]),(500,1000,"legendary",1,1))
                    self.assertEqual(client.get("/v1/gift-art/"+pepe["asset"]).status_code,200)
                    import gzip,json
                    charger=next(g for g in data["catalog"] if g["kind"]=="tecno-charger")
                    self.assertEqual((charger["name"],charger["price"],charger["active"]),("Зарядка TECNO",100,1))
                    charger_response=client.get("/v1/gift-art/"+charger["asset"])
                    self.assertEqual(charger_response.status_code,200)
                    self.assertLess(len(charger_response.content),64*1024)
                    charger_art=json.loads(gzip.decompress(charger_response.content))
                    self.assertEqual((charger_art["w"],charger_art["h"],charger_art["fr"],charger_art["op"]),(512,512,30,90))
                    self.assertTrue(any(layer["ks"]["p"]["a"]==1 for layer in charger_art["layers"]))
                    idol=next(g for g in data["catalog"] if g["kind"]=="ai-hoshino")
                    self.assertEqual((idol["name"],idol["price"],idol["active"]),("Ai Hoshino",250,1))
                    idol_response=client.get("/v1/gift-art/"+idol["asset"])
                    self.assertEqual(idol_response.status_code,200)
                    self.assertLess(len(idol_response.content),64*1024)
                    idol_art=json.loads(gzip.decompress(idol_response.content))
                    self.assertEqual((idol_art["w"],idol_art["h"],idol_art["fr"],idol_art["op"]),(512,512,60,180))
                    self.assertTrue(any(layer["ks"]["s"]["a"]==1 for layer in idol_art["layers"]))
                    self.assertEqual(idol_art["assets"],[])
                    self.assertTrue(idol_art["nm"].endswith("v3"))
                    idol_shapes=next(x["shapes"] for x in idol_art["layers"] if x["nm"]=="Ai Hoshino chibi idol")
                    self.assertTrue(any(s["nm"]=="Animated star eye" for s in idol_shapes))
                    self.assertTrue(any(layer["nm"]=="Glowing concert heart halo" for layer in idol_art["layers"]))
                    self.assertTrue(any(x["ty"]=="gf" for s in idol_shapes for x in s["it"]))
                    with server.db() as db:
                        db.execute("UPDATE catalog_gifts SET price=251,issued=2 WHERE kind='ai-hoshino'")
                        db.execute("DELETE FROM catalog_migrations WHERE name='ai-hoshino-art-v3'")
                        db.commit()
                        server.seed_catalog(db)
                        preserved=db.execute("SELECT price,issued,asset FROM catalog_gifts WHERE kind='ai-hoshino'").fetchone()
                        self.assertEqual(tuple(preserved),(251,2,idol["asset"]))

                    art=json.loads(gzip.decompress(client.get("/v1/gift-art/"+pepe["asset"]).content))
                    self.assertTrue(art["layers"])
                    self.assertEqual((art["w"],art["h"]),(512,512))
                    import base64,hashlib
                    manifest=json.loads(server.Path(server.__file__).with_name("original_gifts.json").read_text())
                    for kind,entry in manifest.items():
                        item=next(g for g in data["catalog"] if g["kind"]==kind)
                        self.assertEqual(item["asset"],hashlib.sha256(base64.b64decode(entry["tgs"])).hexdigest())
                        if "catalog" in entry:
                            for field in ("name","price","supply","rarity"):
                                self.assertEqual(item[field],entry["catalog"][field])
                            self.assertEqual(item["remaining"],item["supply"])

                    with server.db() as db:
                        db.execute("DELETE FROM catalog_migrations WHERE name='original-tgs-v1:plush-pepe'")
                        db.execute("UPDATE catalog_gifts SET asset='',price=501,issued=3 WHERE kind='plush-pepe'")
                        server.seed_catalog(db)
                        after=db.execute("SELECT asset,price,issued FROM catalog_gifts WHERE kind='plush-pepe'").fetchone()
                        self.assertEqual(tuple(after),(pepe["asset"],501,3))
                        db.execute("UPDATE catalog_gifts SET asset='',price=500,issued=0 WHERE kind='plush-pepe'")
                        server.seed_catalog(db)
                        self.assertEqual(db.execute("SELECT asset FROM catalog_gifts WHERE kind='plush-pepe'").fetchone()[0],"")
                        db.execute("UPDATE catalog_gifts SET asset=? WHERE kind='plush-pepe'",(pepe["asset"],))
                    self.assertEqual(client.post("/v1/admin/art",headers=h,content=b"{}").status_code,401)
                    self.assertEqual(client.post("/v1/admin/art",headers=admin,content=b"{}").status_code,400)
                    self.assertNotIn("plush-pepe",[g["kind"] for g in client.get("/v1/gifts",headers=h).json()["catalog"]])
                    self.assertIn("plush-pepe",[g["kind"] for g in client.get("/v1/gifts?dynamic=true",headers=h).json()["catalog"]])
                    edit={k:pepe[k] for k in ("kind","name","emoji","price","rarity","asset")}
                    edit.update(supply=1,upgrade_enabled=True,active=True)
                    self.assertEqual(client.put("/v1/admin/catalog",headers=h,json=edit).status_code,401)
                    self.assertEqual(client.put("/v1/admin/catalog",headers=admin,json=edit).status_code,200)
                    order={"recipient":n,"kind":"plush-pepe","request_id":"one","expected_price":499}
                    self.assertEqual(client.post("/v1/gifts",headers=h,json=order).status_code,412)
                    order["expected_price"]=500
                    first=client.post("/v1/gifts",headers=h,json=order)
                    self.assertEqual(first.status_code,200)
                    self.assertEqual(client.post("/v1/gifts",headers=h,json=order).json(),first.json())
                    order["request_id"]="two"
                    self.assertEqual(client.post("/v1/gifts",headers=h,json=order).status_code,410)
                    self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],500)
                    self.assertEqual(client.get("/v1/users/"+n+"/gifts",headers=h).json()["received"][0]["num"],1)
            finally:
                server.ADMIN_KEY=previous


    def test_admin_user_management(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            previous=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-deployment-000000000"
            admin={"Authorization":"Bearer "+server.ADMIN_KEY}
            try:
                with TestClient(server.app) as client:
                    n,code=server.issue(121)
                    login=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    h={"Authorization":"Bearer "+login.json()["access_token"]}
                    path="/v1/admin/users/"+n
                    self.assertEqual(client.get(path,headers=h).status_code,401)
                    self.assertEqual(client.get("/v1/admin/users",headers=h).status_code,401)
                    self.assertEqual(client.put("/v1/profile",headers=h,json={"name":"Test User","username":"admin_test_user","bio":"Test bio"}).status_code,200)
                    listing=client.get("/v1/admin/users?q=admin_test_user",headers=admin).json()["users"]
                    self.assertEqual(len(listing),1)
                    self.assertEqual(listing[0]["number"],n)
                    self.assertNotIn("telegram_id",listing[0])
                    self.assertNotIn("code_hash",listing[0])
                    self.assertEqual(client.get(path,headers=admin).json()["user"]["balance"],1000)
                    body={"request_id":"a"*32,"delta":500,"reason":"test credit"}
                    self.assertEqual(client.post(path+"/stars",headers=h,json=body).status_code,401)
                    self.assertEqual(client.post(path+"/stars",headers=admin,json=body).json()["balance"],1500)
                    self.assertEqual(client.post(path+"/stars",headers=admin,json=body).json()["balance"],1500)
                    self.assertEqual(client.post(path+"/stars",headers=admin,json={**body,"delta":1}).status_code,409)
                    self.assertEqual(client.post(path+"/stars",headers=admin,json={**body,"request_id":"b"*32,"delta":-2000}).status_code,409)
                    self.assertEqual(client.post(path+"/stars",headers=admin,json={**body,"request_id":"c"*32,"delta":-200}).json()["balance"],1300)
                    grant={"request_id":"d"*32,"kind":"plush-pepe","reason":"test grant"}
                    self.assertEqual(client.post(path+"/gift",headers=h,json=grant).status_code,401)
                    first=client.post(path+"/gift",headers=admin,json=grant)
                    self.assertEqual(first.status_code,200)
                    self.assertEqual(client.post(path+"/gift",headers=admin,json=grant).json(),first.json())
                    self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],1300)
                    received=client.get("/v1/users/"+n+"/gifts",headers=h).json()["received"]
                    self.assertEqual(len(received),1);self.assertNotIn("sender",received[0])
                    self.assertEqual(received[0]["num"],1)
                    with server.db() as db:
                        db.execute("UPDATE catalog_gifts SET supply=1 WHERE kind='plush-pepe'")
                        db.execute("UPDATE accounts SET issued=0 WHERE number=?",(n,))
                    self.assertEqual(client.post(path+"/gift",headers=admin,json={**grant,"request_id":"e"*32}).status_code,410)
                    _,fresh=server.issue(121)
                    freeze={"request_id":"f"*32,"reason":"test freeze","frozen":True}
                    self.assertEqual(client.post(path+"/freeze",headers=h,json=freeze).status_code,401)
                    self.assertEqual(client.post(path+"/freeze",headers=admin,json=freeze).status_code,200)
                    state=client.get("/v1/me",headers=h)
                    self.assertEqual(state.status_code,200)
                    self.assertTrue(state.json()["account_freeze"]["frozen"])
                    self.assertEqual(state.json()["account_freeze"]["reason"],"test freeze")
                    self.assertEqual(client.post("/v1/messages",headers=h,json={"recipient":n,"text":"blocked"}).status_code,403)
                    self.assertEqual(client.put("/v1/profile",headers=h,json={"name":"blocked"}).status_code,403)
                    sync=client.get("/v1/sync",headers=h).json()
                    self.assertTrue(sync["account_freeze"]["frozen"])
                    self.assertTrue(any("Ваш аккаунт заморожен" in m["text"] for m in sync["messages"]))
                    self.assertEqual(client.post("/v1/auth/verify",json={"number":n,"code":fresh}).status_code,401)
                    _,frozen_code=server.issue(121)
                    self.assertEqual(client.post("/v1/auth/verify",json={"number":n,"code":frozen_code}).status_code,200)
                    self.assertEqual(client.get(path,headers=admin).json()["user"]["frozen"],1)
                    self.assertEqual(client.post(path+"/freeze",headers=admin,json={**freeze,"request_id":"1"*32,"frozen":False}).status_code,200)
                    self.assertFalse(client.get("/v1/me",headers=h).json()["account_freeze"]["frozen"])
                    self.assertEqual(client.post("/v1/messages",headers=h,json={"recipient":n,"text":"allowed"}).status_code,200)
                    _,newcode=server.issue(121)
                    self.assertEqual(client.post("/v1/auth/verify",json={"number":n,"code":newcode}).status_code,200)
                    profile=client.get(path,headers=admin).json()
                    self.assertEqual(profile["user"]["balance"],1300)
                    self.assertEqual(profile["user"]["frozen"],0)
                    self.assertEqual(len(profile["gifts"]),1)
                    self.assertEqual(len(profile["audit"]),5)
            finally:
                server.ADMIN_KEY=previous


    def test_original_client_profiles_and_rooms(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def login(tid):
                    n,code=server.issue(tid)
                    res=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    return n,{"Authorization":"Bearer "+res.json()["access_token"]}
                a,ha=login(161);b,hb=login(162);c,hc=login(163)
                path="/v1/profile/partial"
                result=client.put(path,headers=ha,json={"first_name":"Alex","last_name":"Tester","bio":"Bio text","username":"alex_toxic"})
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()["name"],"Alex Tester")
                self.assertEqual(client.put(path,headers=ha,json={"bio":"New bio"}).json()["last_name"],"Tester")
                self.assertFalse(client.get("/v1/username/check?username=alex_toxic",headers=hb).json()["available"])
                self.assertEqual(client.put(path,headers=hb,json={"username":"alex_toxic"}).status_code,409)
                self.assertEqual(client.get("/v1/users-search?q=alex_toxic",headers=hb).json()["users"][0]["number"],a)
                self.assertEqual(client.get("/v1/me",headers=ha).json()["bio"],"New bio")
                room=client.post("/v1/rooms",headers=ha,json={"title":"Private group","kind":"group","members":[b]}).json()
                numeric=room["numeric_id"]
                details=client.get("/v1/rooms/by-id/"+str(numeric),headers=hb).json()
                self.assertEqual(len(details["users"]),2)
                self.assertEqual(client.get("/v1/rooms/by-id/"+str(numeric),headers=hc).status_code,404)
                self.assertIn(numeric,{x["numeric_id"] for x in client.get("/v1/rooms",headers=hb).json()["rooms"]})
                msg=client.post("/v1/rooms/"+room["id"]+"/messages",headers=hb,json={"text":"hello group"}).json()
                self.assertGreater(msg["created"],0)
                self.assertEqual(client.get("/v1/rooms/"+room["id"]+"/messages",headers=ha).json()["messages"][0]["text"],"hello group")
                channel=client.post("/v1/rooms",headers=ha,json={"title":"Private channel","kind":"channel","about":"Channel description","members":[b]}).json()
                self.assertEqual(channel["mode"],"channel")
                self.assertEqual(channel["about"],"Channel description")
                self.assertEqual(client.post("/v1/rooms/"+channel["id"]+"/messages",headers=hb,json={"text":"not allowed"}).status_code,403)
                self.assertEqual(client.post("/v1/rooms/"+channel["id"]+"/messages",headers=ha,json={"text":"channel post"}).status_code,200)
                server.init()
                self.assertEqual(client.get("/v1/rooms/by-id/"+str(numeric),headers=hb).json()["room"]["id"],room["id"])


    def test_incoming_sync_and_presence(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def login(tid):
                    n,code=server.issue(tid)
                    r=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    return n,{"Authorization":"Bearer "+r.json()["access_token"]}
                a,ha=login(181);b,hb=login(182);c,hc=login(183)
                self.assertEqual(client.get("/v1/sync").status_code,401)
                self.assertEqual(client.get("/v1/sync",headers=hb).json()["messages"],[])
                first=client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"hello"}).json()["id"]
                initial=client.get("/v1/sync",headers=hb).json()
                self.assertEqual([m["id"] for m in initial["messages"]],[first])
                self.assertEqual(initial["users"][0]["number"],a)
                self.assertEqual(client.get("/v1/sync",headers=hc).json()["messages"],[])
                self.assertEqual(client.get("/v1/sync",headers=hc).json()["statuses"],[])
                self.assertGreater(client.get("/v1/users/"+b,headers=ha).json()["online_until"],initial["server_time"])
                self.assertEqual(client.get("/v1/users/"+b,headers=hc).json()["last_seen"],0)
                self.assertEqual(client.put("/v1/chats/"+a+"/read",headers=hb,json={"last_id":first}).status_code,200)
                receipt=client.get("/v1/sync",headers=ha).json()
                self.assertEqual(receipt["statuses"][0]["read_outbox"],first)
                self.assertEqual(client.get("/v1/sync",headers=hb).json()["messages"],[])
                second=client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"second"}).json()["id"]
                update=client.get("/v1/sync?after="+str(initial["cursor"]),headers=hb).json()
                self.assertEqual([m["id"] for m in update["messages"]],[second])
                self.assertEqual(client.get("/v1/sync?after="+str(update["cursor"]),headers=hb).json()["messages"],[])
                self.assertEqual(client.put("/v1/users/"+a+"/block",headers=hb,json={"blocked":True}).status_code,200)
                self.assertEqual(client.get("/v1/users/"+b,headers=ha).json()["last_seen"],0)


    def test_referral_rewards_only_after_first_successful_login(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def verify(n,code):
                    return client.post("/v1/auth/verify",json={"number":n,"code":code})
                inviter,code=server.issue(201)
                first=verify(inviter,code)
                self.assertEqual(first.status_code,200)
                h={"Authorization":"Bearer "+first.json()["access_token"]}
                stats=server.referral_stats(201)
                ref=stats["code"]
                self.assertEqual(server.referral_stats(201)["code"],ref)
                self.assertEqual(stats["balance"],1000)
                self.assertIsNone(server.referral_stats(999))
                other,_=server.issue(202)
                other_ref=server.referral_stats(202)["code"]
                invited,invite_code=server.issue(203,ref)
                stats=server.referral_stats(201)
                self.assertEqual((stats["pending"],stats["completed"],stats["earned"],stats["balance"]),(1,0,0,1000))
                wrong="000000" if invite_code!="000000" else "111111"
                self.assertEqual(verify(invited,wrong).status_code,401)
                self.assertEqual(server.referral_stats(201)["balance"],1000)
                # Reopening with another referral cannot change attribution.
                with server.db() as db:
                    db.execute("UPDATE accounts SET issued=0 WHERE number=?",(invited,))
                _,invite_code=server.issue(203,other_ref)
                self.assertEqual(server.referral_stats(202)["total"],0)
                self.assertEqual(verify(invited,invite_code).status_code,200)
                stats=server.referral_stats(201)
                self.assertEqual((stats["pending"],stats["completed"],stats["earned"],stats["balance"]),(0,1,4000,5000))
                self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],5000)
                self.assertEqual(verify(invited,invite_code).status_code,401)
                # Self-referral, returning users and virtual-number changes cannot pay again.
                with server.db() as db:
                    db.execute("UPDATE accounts SET issued=0 WHERE number IN (?,?,?)",(invited,inviter,other))
                _,next_code=server.issue(203,ref)
                phone=server.phone_for(invited,"+7")
                self.assertEqual(verify(phone,next_code).status_code,200)
                _,self_code=server.issue(201,ref)
                self.assertEqual(verify(inviter,self_code).status_code,200)
                _,other_code=server.issue(202,ref)
                self.assertEqual(verify(other,other_code).status_code,200)
                self.assertEqual(server.referral_stats(201)["earned"],4000)
                second,second_code=server.issue(204,ref)
                self.assertEqual(verify(second,second_code).status_code,200)
                server.init()
                self.assertEqual(server.referral_stats(201)["completed"],2)
                self.assertEqual(client.get("/v1/gifts",headers=h).json()["balance"],9000)
                with server.db() as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM admin_user_actions WHERE number=? AND action='referral.reward'",(inviter,)).fetchone()[0],2)
                invalid,invalid_code=server.issue(205,"invalid")
                self.assertEqual(verify(invalid,invalid_code).status_code,200)
                self.assertEqual(server.referral_stats(201)["completed"],2)


    def test_voice_video_avatar_and_gift_profile(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def login(tid):
                    n,code=server.issue(tid)
                    r=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    return n,{"Authorization":"Bearer "+r.json()["access_token"]}
                a,ha=login(221);b,hb=login(222);c,hc=login(223)
                sent=client.post("/v1/gifts",headers=ha,json={"recipient":b,"kind":"heart"})
                self.assertEqual(sent.status_code,200)
                self.assertEqual(client.get("/v1/me",headers=hb).json()["gift_count"],1)
                self.assertEqual(client.get("/v1/users/"+b,headers=ha).json()["gift_count"],0)
                gid=client.get("/v1/users/"+b+"/gifts",headers=hb).json()["received"][0]["id"]
                self.assertEqual(client.put(f"/v1/gifts/{gid}/visibility",headers=hb,json={"visible":True}).status_code,200)
                self.assertEqual(client.get("/v1/users/"+b,headers=ha).json()["gift_count"],1)
                import base64
                # PNG fixture, avatar permissions, replacement and removal.
                png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aKp0AAAAASUVORK5CYII=")
                avatar=client.put("/v1/avatar",headers=ha,content=png)
                self.assertEqual(avatar.status_code,200)
                aid=avatar.json()["avatar"]
                self.assertEqual(client.get("/v1/users/"+a,headers=hb).json()["avatar"],aid)
                self.assertEqual(client.get("/v1/media/"+aid,headers=hb).content,png)
                self.assertEqual(client.get("/v1/media/"+aid).status_code,401)
                self.assertEqual(client.delete("/v1/avatar",headers=ha).status_code,200)
                self.assertEqual(client.get("/v1/media/"+aid,headers=hb).status_code,404)
                # Container signatures are validated; full decoder playback is a device test.
                voice=b"OggS"+bytes(80)
                params={"recipient":b,"name":"voice.ogg","mime":"audio/ogg","kind":"voice","duration":3,"request_id":"123"}
                result=client.post("/v1/attachments",headers=ha,params=params,content=voice)
                self.assertEqual(result.status_code,200)
                self.assertEqual(client.post("/v1/attachments",headers=ha,params=params,content=voice).json(),result.json())
                msg=result.json()
                self.assertEqual(client.get("/v1/media/"+msg["attachment"],headers=hb).content,voice)
                self.assertEqual(client.get("/v1/media/"+msg["attachment"],headers=hc).status_code,404)
                sync=client.get("/v1/sync",headers=hb).json()
                self.assertEqual(len(sync["messages"]),2)
                self.assertIn("🎁",sync["messages"][0]["text"])
                self.assertEqual(sync["messages"][1]["attachment"]["kind"],"voice")
                self.assertEqual(sync["messages"][1]["attachment"]["duration"],3)
                self.assertEqual(client.post("/v1/attachments",headers=ha,params={**params,"request_id":"124"},content=b"invalid").status_code,400)
                video=bytes([0,0,0,24])+b"ftypmp42"+bytes(80)
                v=client.post("/v1/attachments",headers=ha,params={"recipient":b,"name":"video.mp4","mime":"video/mp4","kind":"round","duration":5,"width":360,"height":360,"request_id":"125"},content=video)
                self.assertEqual(v.status_code,200)
                msgs=client.get("/v1/chats/"+a+"/messages",headers=hb).json()["messages"]
                self.assertEqual(msgs[-1]["attachment"]["kind"],"round")
                self.assertEqual(msgs[-1]["attachment"]["width"],360)


class MoneyTests(unittest.TestCase):
    def test_virtual_money(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"money.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            old=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-deployment-000000000"
            try:
                with TestClient(server.app) as client:
                    def register(tid):
                        n,code=server.issue(tid)
                        r=client.post("/v1/auth/verify",json={"number":n,"code":code})
                        self.assertEqual(r.status_code,200)
                        return n,{"Authorization":"Bearer "+r.json()["access_token"]}
                    a,ha=register(501);b,hb=register(502)
                    admin={"Authorization":"Bearer "+server.ADMIN_KEY}
                    self.assertEqual(client.get("/v1/money",headers=ha).json()["gram_milli"],0)
                    self.assertEqual(client.get("/v1/money").status_code,401)
                    order={"request_id":"a"*32,"grams":5,"expected_rate":100,"direction":"stars_to_gram"}
                    out=client.post("/v1/money/exchange",headers=ha,json=order)
                    self.assertEqual(out.status_code,200);self.assertEqual(out.json()["gram_milli"],5000)
                    self.assertEqual(out.json()["stars"],500)
                    self.assertEqual(client.post("/v1/money/exchange",headers=ha,json=order).json(),out.json())
                    transfer={"request_id":"b"*32,"recipient":b,"gram_milli":1250}
                    self.assertEqual(client.post("/v1/money/transfer",headers=ha,json=transfer).status_code,200)
                    self.assertEqual(client.post("/v1/money/transfer",headers=ha,json=transfer).status_code,200)
                    self.assertEqual(client.get("/v1/money",headers=hb).json()["gram_milli"],1250)
                    self.assertEqual(client.post("/v1/money/transfer",headers=ha,json={**transfer,"request_id":"c"*32,"gram_milli":999999}).status_code,409)
                    self.assertEqual(client.get("/v1/money",headers=ha).json()["gram_milli"],3750)
                    self.assertEqual(client.put("/v1/admin/money",headers=admin,json={"stars_per_gram":200}).status_code,200)
                    self.assertEqual(client.post("/v1/money/exchange",headers=ha,json={**order,"request_id":"d"*32}).status_code,412)
                    self.assertEqual(client.post("/v1/admin/users/"+b+"/gram",headers=admin,json={"request_id":"e"*32,"reason":"test","delta_milli":1000}).status_code,200)
                    self.assertEqual(client.get("/v1/money",headers=hb).json()["gram_milli"],2250)
                    self.assertEqual(len(client.get("/v1/money/history",headers=hb).json()["transactions"]),2)
                    self.assertEqual(client.post("/v1/admin/users/"+a+"/freeze",headers=admin,json={"request_id":"f"*32,"reason":"test","frozen":True}).status_code,200)
                    self.assertEqual(client.get("/v1/money",headers=ha).status_code,200)
                    self.assertEqual(client.post("/v1/money/transfer",headers=ha,json={**transfer,"request_id":"g"*32}).status_code,403)
            finally:
                server.ADMIN_KEY=old

class StoryRatingTests(unittest.TestCase):
    def test_premium_colors_and_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"test.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def account(tid):
                    n,code=server.issue(tid)
                    login=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    return n,{"Authorization":"Bearer "+login.json()["access_token"]}
                n,h=account(942)
                other,ho=account(943)
                path="/v1/premium/color"
                self.assertEqual(client.put(path,headers=h,json={"color":3}).status_code,403)
                self.assertEqual(client.put("/v1/profile/partial",headers=h,json={"bio":"a"*200}).status_code,403)
                now=int(server.time.time())
                with server.db() as c:
                    c.execute("INSERT INTO premium_subscriptions VALUES (?,?,?,?,?,?,?)",(n,1,1499,now,1,now+86400,0))
                self.assertEqual(client.get("/v1/premium",headers=h).json()["limits"]["attachment_mb"],48)
                self.assertEqual(client.put(path,headers=h,json={"color":3}).status_code,200)
                self.assertEqual(client.put(path,headers=h,json={"color":4,"for_profile":True}).status_code,200)
                self.assertEqual(client.get("/v1/users/"+n,headers=ho).json()["premium_name_color"],3)
                self.assertEqual(client.get("/v1/users/"+n,headers=ho).json()["premium_profile_color"],4)
                self.assertEqual(client.put("/v1/profile/partial",headers=h,json={"bio":"a"*200}).status_code,200)
                mid=client.post("/v1/messages",headers=h,json={"recipient":other,"text":"Hi"}).json()["id"]
                self.assertEqual(client.put(f"/v1/messages/{mid}/reaction",headers=ho,json={"emoji":"💎"}).status_code,403)
                self.assertEqual(client.put(f"/v1/messages/{mid}/reaction",headers=h,json={"emoji":"💎"}).status_code,200)
                self.assertEqual(client.get("/v1/chats/"+n+"/messages",headers=ho).json()["messages"][-1]["reactions"][0]["emoji"],"💎")
                ev=client.get("/v1/sync?reaction_after=0",headers=ho).json()["reaction_events"][-1]
                self.assertEqual(ev["message_id"],mid)
                self.assertEqual(ev["reactions"][0]["chosen"],0)
                self.assertEqual(client.get("/v1/sync?reaction_after="+str(ev["id"]),headers=ho).json()["reaction_events"],[])
                with server.db() as c:c.execute("UPDATE premium_subscriptions SET paid_until=0 WHERE number=?",(n,))
                self.assertEqual(client.get("/v1/users/"+n,headers=ho).json()["premium_name_color"],-1)
                self.assertEqual(client.get("/v1/premium",headers=h).json()["limits"]["attachment_mb"],24)
                self.assertEqual(client.put(path,headers=h,json={"color":-1}).status_code,200)

    def test_weekly_limit_premium_media_and_gift_rating(self):
        import time
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"story.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def register(tid):
                    n,code=server.issue(tid)
                    r=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(r.status_code,200)
                    return n,{"Authorization":"Bearer "+r.json()["access_token"]}
                a,ha=register(601);b,hb=register(602)
                self.assertEqual(client.get("/v1/stories/quota",headers=ha).json()["remaining"],100)
                now=int(time.time())
                with server.db() as c:
                    c.executemany("INSERT INTO story_publications VALUES (?,?,?)",[(-i-1,a,now) for i in range(99)])
                one=client.post("/v1/stories",headers=ha,json={"text":"Last free story"})
                self.assertEqual(one.status_code,200)
                self.assertEqual(client.delete("/v1/stories/"+str(one.json()["id"]),headers=ha).status_code,200)
                self.assertEqual(client.post("/v1/stories",headers=ha,json={"text":"Over quota"}).status_code,429)
                with server.db() as c:
                    c.execute("INSERT INTO premium_subscriptions VALUES (?,?,?,?,?,?,?)",(a,1,1499,now,1,now+86400,0))
                self.assertIsNone(client.get("/v1/stories/quota",headers=ha).json()["limit"])
                self.assertEqual(client.post("/v1/stories",headers=ha,json={"text":"Premium story"}).status_code,200)
                raw=b"\xff\xd8\xff\xe0"+b"x"*64
                params={"kind":"photo","audience":"public","period":172800,"request_id":"test-story-1"}
                photo=client.post("/v1/stories/media",headers=ha,params=params,content=raw)
                self.assertEqual(photo.status_code,200,photo.text)
                mid=photo.json()["id"];asset=photo.json()["attachment"]["id"]
                self.assertEqual(client.get("/v1/media/"+asset,headers=hb).status_code,200)
                self.assertEqual(client.post("/v1/stories/media",headers=ha,params=params,content=raw).json()["id"],mid)
                self.assertEqual(client.delete("/v1/stories/"+str(mid),headers=hb).status_code,404)
                self.assertEqual(client.delete("/v1/stories/"+str(mid),headers=ha).status_code,200)
                self.assertEqual(client.get("/v1/media/"+asset,headers=hb).status_code,404)
                self.assertEqual(client.post("/v1/stories/media",headers=hb,params={**params,"request_id":"test-story-2"},content=raw).status_code,403)
                gift=client.post("/v1/gifts",headers=ha,json={"recipient":b,"kind":"heart","request_id":"story-rating-gift-001"})
                self.assertEqual(gift.status_code,200,gift.text)
                self.assertEqual(client.get("/v1/me",headers=ha).json()["rating"]["points"],50)
                received=client.get("/v1/users/"+b+"/gifts",headers=hb).json()["received"]
                gid=received[0]["id"]
                self.assertEqual(client.post("/v1/gifts/"+str(gid)+"/sell",headers=ha).status_code,404)
                sale=client.post("/v1/gifts/"+str(gid)+"/sell",headers=hb)
                self.assertEqual(sale.status_code,200,sale.text);self.assertEqual(sale.json()["proceeds"],25)
                self.assertEqual(client.post("/v1/gifts/"+str(gid)+"/sell",headers=hb).json(),sale.json())
                self.assertEqual(client.get("/v1/me",headers=ha).json()["rating"]["points"],0)
                self.assertEqual(client.get("/v1/users/"+b+"/gifts",headers=hb).json()["received"],[])

class RegistrationBotCenterTests(unittest.TestCase):
    def test_owned_orders_and_daily_bonus(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"bot-center.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                a,code=server.issue(701)
                self.assertEqual(client.post("/v1/auth/verify",json={"number":a,"code":code}).status_code,200)
                b,code=server.issue(702)
                self.assertEqual(client.post("/v1/auth/verify",json={"number":b,"code":code}).status_code,200)
                with server.db() as c:
                    c.execute("INSERT INTO registration_bot_orders(id,telegram_id,action,value,rate,created) VALUES (?,?,?,?,?,?)",("test-order",701,"stars_to_gram",1,100,int(server.time.time())))
                with self.assertRaises(server.HTTPException):
                    server.registration_bot_confirm(702,"test-order")
                result=server.registration_bot_confirm(701,"test-order")
                self.assertEqual(server.registration_bot_confirm(701,"test-order"),result)
                with server.db() as c:
                    self.assertEqual(server.money_state(c,a)["gram_milli"],1000)
                    self.assertEqual(server.money_state(c,a)["stars"],900)
                server.registration_bot_daily(701)
                with server.db() as c:
                    balance=server.money_state(c,a)["stars"]
                server.registration_bot_daily(701)
                with server.db() as c:
                    self.assertEqual(server.money_state(c,a)["stars"],balance)
                    c.execute("INSERT INTO account_freezes VALUES (?,?,?)",(a,"test",int(server.time.time())))
                with self.assertRaises(server.HTTPException):
                    server.registration_bot_daily(701)
                self.assertEqual(len(server.registration_bot_menu()),6)

class RegistrationTopupTests(unittest.TestCase):
    def test_xtr_topups(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"topup.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                n,code=server.issue(801)
                self.assertEqual(client.post("/v1/auth/verify",json={"number":n,"code":code}).status_code,200)
                with patch.object(server,"api") as api:
                    server.registration_topup_invoice(801,"stars",1)
                    method,invoice=api.call_args.args
                    self.assertEqual(method,"sendInvoice")
                    self.assertEqual(invoice["currency"],"XTR")
                    self.assertEqual(invoice["prices"][0]["amount"],1)
                    payload=invoice["payload"]
                p={"id":"pre1","invoice_payload":payload,"currency":"XTR","total_amount":1}
                for tid,wrong in [(802,p),(801,{**p,"total_amount":2}),(801,{**p,"currency":"USD"})]:
                    with self.assertRaises(server.HTTPException):
                        server.registration_topup_precheckout(tid,wrong)
                server.registration_topup_precheckout(801,p)
                server.registration_topup_precheckout(801,p)
                with server.db() as c:
                    self.assertEqual(server.money_state(c,n)["stars"],1000)
                paid={**p,"telegram_payment_charge_id":"test-charge-1"}
                server.registration_topup_success(801,paid)
                self.assertIsNone(server.registration_topup_success(801,paid))
                with server.db() as c:
                    self.assertEqual(server.money_state(c,n)["stars"],1500)
                with patch.object(server,"api") as api:
                    server.registration_topup_invoice(801,"gram",5)
                    invoice=api.call_args.args[1]
                p={"id":"pre2","invoice_payload":invoice["payload"],"currency":"XTR","total_amount":5}
                server.registration_topup_precheckout(801,p)
                paid={**p,"telegram_payment_charge_id":"test-charge-2"}
                with server.db() as c:
                    c.execute("INSERT INTO account_freezes VALUES (?,?,?)",(n,"test",int(server.time.time())))
                server.registration_topup_success(801,paid)
                with server.db() as c:
                    self.assertEqual(server.money_state(c,n)["gram_milli"],25000)
                    self.assertEqual(server.money_state(c,n)["stars"],1500)
                with self.assertRaises(server.HTTPException):
                    server.registration_topup_invoice(801,"stars",1)

class LauncherConfigTests(unittest.TestCase):
    def test_launcher_config(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"launcher.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            old=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-deployment-000000000"
            try:
                with TestClient(server.app) as client:
                    admin={"Authorization":"Bearer "+server.ADMIN_KEY}
                    self.assertEqual(client.get("/v1/admin/launcher").status_code,401)
                    self.assertEqual(client.get("/v1/admin/launcher",headers=admin).json()["icon"],"DEFAULT")
                    self.assertEqual(client.put("/v1/admin/launcher",headers=admin,json={"icon":"PREMIUM"}).status_code,422)
                    self.assertEqual(client.put("/v1/admin/launcher",headers=admin,json={"icon":"AQUA"}).status_code,200)
                    n,code=server.issue(901)
                    auth={"Authorization":"Bearer "+client.post("/v1/auth/verify",json={"number":n,"code":code}).json()["access_token"]}
                    self.assertEqual(client.get("/v1/sync",headers=auth).json()["launcher_icon_default"],"AQUA")
            finally:
                server.ADMIN_KEY=old

class ToxicPrivacyTests(unittest.TestCase):
    def test_ghost_deletion_metadata_and_profile_effect(self):
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"privacy.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                def register(tid):
                    n,code=server.issue(tid)
                    response=client.post("/v1/auth/verify",json={"number":n,"code":code})
                    self.assertEqual(response.status_code,200)
                    return n,{"Authorization":"Bearer "+response.json()["access_token"]}
                a,ha=register(1101);b,hb=register(1102);other,hc=register(1103)
                mid=client.post("/v1/messages",headers=ha,json={"recipient":b,"text":"private test"}).json()["id"]
                initial=client.get("/v1/sync",headers=hb).json()
                self.assertEqual(initial["messages"][0]["id"],mid)
                client.get("/v1/sync?ghost=true",headers=hb)
                with server.db() as c:
                    self.assertLessEqual(c.execute("SELECT last_seen FROM presence WHERE number=?",(b,)).fetchone()[0],int(server.time.time())-25)
                self.assertEqual(client.delete(f"/v1/messages/{mid}?everyone=true",headers=ha).status_code,200)
                deleted=client.get("/v1/sync",headers=hb).json()
                self.assertEqual(deleted["deleted_messages"][0]["message_id"],mid)
                self.assertNotIn("private test",str(deleted))
                self.assertEqual(client.get("/v1/sync",headers=hc).json()["deleted_messages"],[])
                self.assertEqual(client.get("/v1/sync?deleted_after="+str(deleted["deleted_cursor"]),headers=hb).json()["deleted_messages"],[])
                self.assertEqual(client.put("/v1/profile/effect",headers=ha,json={"effect":"gold"}).status_code,200)
                self.assertEqual(client.get("/v1/users/"+a,headers=hb).json()["profile_effect"],"gold")
                self.assertEqual(client.put("/v1/profile/effect",headers=ha,json={"effect":"invalid"}).status_code,422)

class IdeasTests(unittest.TestCase):
    def test_pairing_queue_and_delivery(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"ideas.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            old=server.ADMIN_KEY
            server.ADMIN_KEY="test-admin-key-not-for-deployment-000000000"
            try:
                with TestClient(server.app) as client:
                    admin={"Authorization":"Bearer "+server.ADMIN_KEY}
                    self.assertEqual(client.post("/v1/admin/ideas/link").status_code,401)
                    token=client.post("/v1/admin/ideas/link",headers=admin).json()["command"].split()[1]
                    self.assertFalse(server.ideas_link(100,"a"*32))
                    self.assertTrue(server.ideas_link(100,token))
                    self.assertFalse(server.ideas_link(200,token))
                    self.assertIsNone(server.ideas_submit(200,{},1,"not in draft"))
                    with patch.object(server,"registration_bot_send"):
                        server.ideas_begin(200)
                    result=server.ideas_submit(200,{"first_name":"Test","username":"tester"},2,"Add themes")
                    self.assertIn("✅",result)
                    self.assertIn("✅",server.ideas_submit(200,{},2,"Add themes"))
                    self.assertEqual(client.get("/v1/admin/ideas",headers=admin).json()["pending"],1)
                    with patch.object(server,"registration_bot_send",side_effect=RuntimeError("network")):
                        self.assertFalse(server.ideas_deliver_once())
                    self.assertEqual(client.get("/v1/admin/ideas",headers=admin).json()["pending"],1)
                    with server.db() as c:c.execute("UPDATE ideas_inbox SET retry_at=0")
                    with patch.object(server,"registration_bot_send") as send:
                        self.assertTrue(server.ideas_deliver_once())
                        self.assertEqual(send.call_args.args[0],100)
                        self.assertIn("Add themes",send.call_args.args[1])
                        self.assertIn("@tester",send.call_args.args[1])
                        self.assertFalse(server.ideas_deliver_once())
                    self.assertEqual(client.get("/v1/admin/ideas",headers=admin).json()["pending"],0)
            finally:
                server.ADMIN_KEY=old

class RegistrationModerationTests(unittest.TestCase):
    def test_owner_only_bans_and_directory(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"moderation.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                with server.db() as c:
                    token=server.ideas_create_link(c)
                self.assertTrue(server.ideas_link(1201,token))
                server.registration_bot_track(1202,{"first_name":"New","username":"new_user"})
                n,code=server.issue(1203)
                result=client.post("/v1/auth/verify",json={"number":n,"code":code})
                self.assertEqual(result.status_code,200)
                auth={"Authorization":"Bearer "+result.json()["access_token"]}
                with patch.object(server,"registration_bot_send") as send:
                    server.registration_bot_mod_action(1201,"mod:list:0")
                    self.assertIn("new_user",str(send.call_args))
                    self.assertIn("1203",str(send.call_args))
                    with self.assertRaises(server.HTTPException):
                        server.registration_bot_mod_action(1202,"mod:list:0")
                for actor,target in [(1202,1203),(1201,1201),(1201,9999)]:
                    with self.assertRaises(server.HTTPException):
                        server.registration_bot_mod_change(actor,target,True)
                self.assertTrue(server.registration_bot_mod_change(1201,1203,True))
                self.assertFalse(server.registration_bot_mod_change(1201,1203,True))
                with server.db() as c:
                    self.assertTrue(server.registration_bot_banned(c,1203))
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM registration_bot_moderation").fetchone()[0],1)
                self.assertEqual(client.get("/v1/me",headers=auth).status_code,200)
                self.assertTrue(server.registration_bot_mod_change(1201,1203,False))
                with server.db() as c:
                    self.assertFalse(server.registration_bot_banned(c,1203))
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM registration_bot_moderation").fetchone()[0],2)

class PythonCatalogTests(unittest.TestCase):
    def test_catalog(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temp:
            server.DB=str(Path(temp)/"python-catalog.sqlite3")
            server.PEPPER="test-only-key-not-for-deployment-0000000"
            server.TOKEN=""
            with TestClient(server.app) as client:
                self.assertEqual(client.get("/v1/plugins/python").status_code,401)
                n,code=server.issue(1901)
                response=client.post("/v1/auth/verify",json={"number":n,"code":code})
                self.assertEqual(response.status_code,200)
                h={"Authorization":"Bearer "+response.json()["access_token"]}
                data=client.get("/v1/plugins/python",headers=h).json()
                self.assertEqual(data["sdk"],1)
                self.assertTrue(data["plugins"])
                for p in data["plugins"]:
                    self.assertEqual(hashlib.sha256(p["source"].encode("utf-8")).hexdigest(),p["sha256"])
                    compile(p["source"],"<catalog>","exec")

if __name__=="__main__":
    unittest.main()
