"""Build-time import of pinned original TGS files; no runtime network requests."""
import base64, gzip, hashlib, io, json, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
spec = json.loads((ROOT / "extra_gifts_sources.json").read_text())
assert spec["source"] == "ssamy2/TelegramGiftsAssests"

def download(item):
    url = "https://raw.githubusercontent.com/" + spec["source"] + "/" + spec["commit"] + "/" + quote(item["path"],safe="/")
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response:
                data = response.read(256 * 1024 + 1)
            if len(data) != item["size"] or hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() != item["sha"]:
                raise ValueError("Git blob checksum mismatch")
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                raw = stream.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise ValueError("Oversized animation")
            art = json.loads(raw)
            if art.get("w") != 512 or art.get("h") != 512 or not isinstance(art.get("layers"), list) or not art["layers"]:
                raise ValueError("Invalid TGS dimensions/layers")
            return item["kind"], {"source": url, "blob": item["sha"], "tgs": base64.b64encode(data).decode("ascii"), "catalog": {"name": item["name"], "emoji": item["emoji"], "price": item["price"], "supply": 0, "rarity": "rare"}}
        except Exception as exc:
            if attempt == 2:
                raise RuntimeError("Cannot import " + item["kind"]) from exc
            time.sleep(1 + attempt)

with ThreadPoolExecutor(max_workers=8) as pool:
    manifest = dict(pool.map(download, spec["gifts"]))
target = ROOT / "extra_gifts.json"
target.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("Verified original TGS files:", len(manifest))

# Collectible variants: the upstream repository contains some missing rarity metadata.
# Do not issue models without source metadata; normalize verified weights.
models_spec=json.loads((ROOT/"upgrade_models_sources.json").read_text())
assert models_spec["source"]==spec["source"] and models_spec["commit"]==spec["commit"]
def import_model(item):
    download_item=dict(item,kind=item["path"],emoji="",price=1)
    _,result=download(download_item)
    return {"name":item["name"].replace("_"," ").title(),"source_weight":item["weight"],"tgs":result["tgs"],"blob":item["sha"]}
models={}
with ThreadPoolExecutor(max_workers=8) as pool:
    for kind,items in models_spec["gifts"].items():
        # Folder membership alone is not enough: require the source model metadata.
        verified=[item for item in items if item["weight"] is not None and item["weight"]>0]
        if not verified:raise ValueError("No verified models for "+kind)
        models[kind]=list(pool.map(import_model,verified))
        known=sum(x["source_weight"] or 0 for x in models[kind])
        missing=sum(x["source_weight"] is None for x in models[kind])
        weights=[(x["source_weight"] or max(1,(1000-known)/max(1,missing))) for x in models[kind]]
        total=sum(weights)
        scaled=[w*1000/total for w in weights]
        integer=[int(w) for w in scaled]
        for i in sorted(range(len(integer)),key=lambda i:scaled[i]-integer[i],reverse=True)[:1000-sum(integer)]:integer[i]+=1
        for x,w in zip(models[kind],integer):x["permille"]=w
(ROOT/"upgrade_models.json").write_text(json.dumps(models,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print("Verified collectible TGS variants:",{k:len(v) for k,v in models.items()})
from fetch_jester_attributes import main as import_jester_attributes
import_jester_attributes()
