import os,tempfile,unittest,uuid
from pathlib import Path
from fastapi import HTTPException
# Never use the production volume or credentials in build tests.
tmp=tempfile.TemporaryDirectory()
os.environ["POWER_NFT_DB"]=str(Path(tmp.name)/"test.sqlite")
os.environ["POWERGRAM_ADMIN_IDS"]="101"
import main

S=main.STUDIO
A=S["Action"]
DESIGN={"gift_id":"9223372036854775800","title":"Test","model":"Model","backdrop":"Backdrop","pattern":"Pattern","number":777}
def token(uid):
    t="test_"+str(uid)+"_session"
    with main.db() as c:
        c.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?)",(main.token_digest(t),uid,int(main.time.time())+3600))
    return "Bearer "+t
def act(t,op,nonce=None,**kwargs):
    return S["action"](A(nonce=nonce or uuid.uuid4().hex,op=op,**kwargs),t)
def state(t): return S["state"](t)
class StudioTests(unittest.TestCase):
    def setUp(self):
        with main.db() as c:
            for t in ("pn_ops","pn_ledger","pn_listings","pn_offers","pn_items","pn_folders","pn_bans","pn_admin_audit","pn_posts","pn_comments","pn_channels","pn_messages","pn_blocks","pn_accounts","sessions"):
                c.execute("DELETE FROM "+t)
        self.a=token(101);self.b=token(102);self.c=token(103)
        for t in (self.a,self.b,self.c):state(t)
    def create(self,t):return act(t,"mint",design=DESIGN)["item"]
    def settings(self,t,**kwargs):
        act(t,"settings",settings={**state(t)["settings"],**kwargs})
    def test_purchase_replay_and_transfer(self):
        n=uuid.uuid4().hex
        i=act(self.a,"mint",nonce=n,design=DESIGN)["item"]
        self.assertEqual(act(self.a,"mint",nonce=n,design=DESIGN)["item"],i)
        self.assertEqual(state(self.a)["stars"],9900)
        self.assertEqual(state(self.a)["items"][0]["design"]["gift_id"],DESIGN["gift_id"])
        self.settings(self.a,status=i,public=True)
        act(self.a,"list",item=i,amount=300)
        with self.assertRaises(HTTPException):act(self.b,"buy",item=i,amount=1)
        act(self.b,"buy",item=i,amount=300)
        self.assertEqual(state(self.a)["stars"],10200)
        self.assertEqual(state(self.b)["stars"],9700)
        self.assertEqual(state(self.a)["settings"]["status"],"")
        self.assertEqual(state(self.b)["items"][0]["owner"],102)
        with self.assertRaises(HTTPException):act(self.c,"buy",item=i,amount=300)
        with self.assertRaises(HTTPException):act(self.a,"gift",item=i,target=103)
        act(self.b,"gift",item=i,target=103)
        self.assertEqual(len(state(self.c)["items"]),1)
    def test_offers_and_private_inventory(self):
        i=self.create(self.a)
        with self.assertRaises(HTTPException):act(self.b,"offer",item=i,amount=200)
        self.settings(self.a,public=True)
        o=act(self.b,"offer",item=i,amount=200)["offer"]
        with self.assertRaises(HTTPException):act(self.c,"accept",offer=o)
        act(self.a,"accept",offer=o)
        self.assertEqual(state(self.b)["items"][0]["id"],i)
        self.assertEqual(state(self.b)["offers"][0]["state"],"accepted")
        self.assertEqual(state(self.a)["stars"],10100)
    def test_folders_upgrade_and_craft(self):
        i=self.create(self.a);j=self.create(self.a)
        act(self.a,"folder_create",name="Rare")
        act(self.a,"organize",item=i,name="Rare",pinned=True)
        self.settings(self.a,public=True,status=i)
        act(self.a,"organize",item=i,name="Rare",hidden=True)
        self.assertEqual(state(self.a)["settings"]["status"],"")
        act(self.a,"upgrade",item=i,design={**DESIGN,"number":123})
        new=act(self.a,"craft",item=i,second=j,design=DESIGN)["item"]
        items=state(self.a)["items"]
        self.assertEqual(len(items),1);self.assertEqual(items[0]["id"],new);self.assertEqual(items[0]["level"],2)
    def test_message_permission_and_bans(self):
        with self.assertRaises(HTTPException):act(self.a,"message",target=102,body="hello")
        self.settings(self.b,allow_messages=True)
        act(self.a,"message",target=102,body="hello")
        self.assertEqual(len(S["messages"](self.b)["messages"]),1)
        self.assertEqual(len(S["messages"](self.c)["messages"]),0)
        act(self.b,"block",target=101)
        with self.assertRaises(HTTPException):act(self.a,"message",target=102,body="blocked")
        with self.assertRaises(HTTPException):act(self.b,"ban",target=103)
        act(self.a,"ban",target=102,body="test")
        with self.assertRaises(HTTPException):state(self.b)
        act(self.a,"unban",target=102)
        self.assertEqual(state(self.b)["uid"],102)
    def test_channel_visibility_and_posts(self):
        id=act(self.a,"channel_create",name="Local",public=False)["channel"]
        with self.assertRaises(HTTPException):S["channel_detail"](id,self.b)
        act(self.a,"channel_edit",channel=id,name="Local",public=True,metrics={"subscribers":123,"growth_per_day":10})
        post=act(self.a,"post",channel=id,body="Test")["post"]
        act(self.b,"comment",post=post,body="Comment")
        data=S["channel_detail"](id,self.b)
        self.assertEqual(data["metrics"]["subscribers"],123)
        self.assertEqual(data["posts"][0]["comments"][0]["body"],"Comment")
    def test_exchange_reset_and_profile(self):
        act(self.a,"exchange",currency="gram",amount=10)
        self.assertEqual(state(self.a)["stars"],10050)
        self.assertEqual(state(self.a)["gram"],990)
        i=self.create(self.a)
        self.settings(self.a,public=True,display_number="+888 1234",display_username="TestName",status=i)
        self.assertNotIn("display_number",S["public_profile"](101,self.b)["settings"])
        self.assertEqual(main.profile(101)["studio_status"]["number"],777)
        act(self.a,"reset_settings")
        self.assertEqual(len(state(self.a)["items"]),1)
        self.assertEqual(state(self.a)["gram"],990)
if __name__=="__main__":unittest.main()
