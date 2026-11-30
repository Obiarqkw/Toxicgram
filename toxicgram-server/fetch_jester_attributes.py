"""Import pinned Jester Hat symbol/backdrop PNG assets for native gift renderer.

The upstream metadata lists name and rarity but not TL color values or TGS symbols.
Derive native gradient colors from the source raster and convert source masks into
static vector TGS. No substitute symbols are invented.
"""
import base64, gzip, hashlib, io, json, time
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageChops, ImageStat

ROOT=Path(__file__).resolve().parent
spec=json.loads((ROOT/"jester_hat_attributes_sources.json").read_text())

def read_png(item):
    url="https://raw.githubusercontent.com/"+spec["source"]+"/"+spec["commit"]+"/"+quote(item["path"],safe="/")
    for attempt in range(3):
        try:
            with urlopen(url,timeout=30) as r:
                raw=r.read(1024*1024+1)
            if len(raw)!=item["size"] or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=item["sha"]:
                raise ValueError("PNG blob mismatch")
            with Image.open(io.BytesIO(raw)) as im:
                if im.format!="PNG" or max(im.size)>4096:raise ValueError("Invalid PNG")
                return im.convert("RGBA")
        except Exception as exc:
            if attempt==2:raise RuntimeError("Cannot import "+item["path"]) from exc
            time.sleep(attempt+1)

def normalized(items):
    total=sum(x["weight"] for x in items)
    exact=[x["weight"]*1000/total for x in items]
    weights=[int(x) for x in exact]
    for i in sorted(range(len(items)),key=lambda i:exact[i]-weights[i],reverse=True)[:1000-sum(weights)]:
        weights[i]+=1
    return [dict(x,permille=w) for x,w in zip(items,weights)]

def color(rgb):return (rgb[0]<<16)|(rgb[1]<<8)|rgb[2]
def backdrop(item):
    im=read_png(item).convert("RGB").resize((64,64),Image.Resampling.BOX)
    center=tuple(round(x) for x in ImageStat.Stat(im.crop((28,28,36,36))).median)
    corners=[im.crop((0,0,6,6)),im.crop((58,0,64,6)),im.crop((0,58,6,64)),im.crop((58,58,64,64))]
    edge=tuple(round(sum(ImageStat.Stat(p).median[i] for p in corners)/4) for i in range(3))
    pattern=tuple(round(x*.65+255*.35) for x in center)
    text=tuple(round(x*.15+255*.85) for x in center)
    return {"name":item["name"],"id":item["id"],"permille":item["permille"],"center":color(center),"edge":color(edge),"pattern":color(pattern),"text":color(text),"source_blob":item["sha"]}

def pattern(item):
    im=read_png(item)
    alpha=im.getchannel("A")
    if alpha.getextrema()[0]<240:
        mask=alpha
    else:
        rgb=im.convert("RGB")
        bg=tuple(round(x) for x in ImageStat.Stat(rgb.crop((0,0,min(5,rgb.width),min(5,rgb.height)))).median)
        diff=ImageChops.difference(rgb,Image.new("RGB",rgb.size,bg))
        channels=diff.split()
        mask=ImageChops.lighter(ImageChops.lighter(channels[0],channels[1]),channels[2])
    mask=mask.point(lambda x:255 if x>=32 else 0)
    bounds=mask.getbbox()
    if not bounds:raise ValueError("Blank symbol "+item["name"])
    mask=mask.crop(bounds)
    mask.thumbnail((112,112),Image.Resampling.LANCZOS)
    w,h=mask.size;step=416/max(w,h);ox=(512-w*step)/2;oy=(512-h*step)/2
    p=lambda v:{"a":0,"k":v}
    paths=[]
    for y in range(h):
        x=0
        while x<w:
            if mask.getpixel((x,y))<96:x+=1;continue
            left=x
            while x<w and mask.getpixel((x,y))>=96:x+=1
            x1=round(ox+left*step,3);x2=round(ox+x*step,3)
            y1=round(oy+y*step,3);y2=round(oy+(y+1)*step,3)
            paths.append({"ty":"sh","ks":p({"i":[[0,0]]*4,"o":[[0,0]]*4,"v":[[x1,y1],[x2,y1],[x2,y2],[x1,y2]],"c":True})})
    if not paths:raise ValueError("Empty symbol "+item["name"])
    art={"v":"5.7.4","fr":30,"ip":0,"op":30,"w":512,"h":512,"nm":item["name"],"ddd":0,"assets":[],"layers":[{"ddd":0,"ind":1,"ty":4,"nm":"Source symbol","sr":1,"ks":{"o":p(100),"r":p(0),"p":p([0,0,0]),"a":p([0,0,0]),"s":p([100,100,100])},"ao":0,"shapes":paths+[{"ty":"fl","c":p([1,1,1,1]),"o":p(100),"r":1}],"ip":0,"op":30,"st":0,"bm":0}]}
    raw=gzip.compress(json.dumps(art,separators=(",",":")).encode(),mtime=0)
    if len(raw)>256*1024:raise ValueError("Oversized symbol")
    return {"name":item["name"],"id":item["id"],"permille":item["permille"],"source_blob":item["sha"],"tgs":base64.b64encode(raw).decode("ascii")}

def items(key,base):
    return [dict(item,id=base+i) for i,item in enumerate(normalized(spec[key]))]

def main():
    with ThreadPoolExecutor(max_workers=8) as pool:
        backs=list(pool.map(backdrop,items("backdrops",1000)))
        symbols=list(pool.map(pattern,items("symbols",10000)))
    (ROOT/"jester_hat_attributes.json").write_text(json.dumps({"backdrops":backs,"symbols":symbols},ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("Imported Jester Hat source attributes:",len(backs),len(symbols))
if __name__=="__main__":main()
