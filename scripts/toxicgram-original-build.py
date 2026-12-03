#!/usr/bin/env python3
"""Prepare original Telegram sources for an isolated Powergram development build."""
import json
from pathlib import Path
import re

root=Path("TMessagesProj")
# Recolor the approved artwork, retaining the white emblem and shading.
from PIL import Image
icon_dir=root/"src/main/res/drawable-nodpi"
# Original Powergram emblem; internal resource names stay compatible.
from PIL import ImageDraw
source=Image.new("RGB",(512,512),(12,26,48))
draw=ImageDraw.Draw(source)
for y in range(512):
    t=y/511
    draw.line((0,y,512,y), fill=(int(15+14*t),int(48+48*t),int(94+88*t)))
draw.rounded_rectangle((76,76,436,436),radius=100,fill=(16,34,65),outline=(95,195,255),width=10)
draw.polygon([(278,106),(160,284),(242,284),(218,406),(352,222),(268,222)],fill=(255,219,83))
source.save(icon_dir/"toxicgram_launcher_image.webp",format="WEBP",lossless=True)
hsv=source.convert("HSV")
for name,shift,dim in [("vintage",100,1),("aqua",46,1),("premium",148,1),("turbo",190,1),("nox",0,0.43)]:
    pixels=[((h+shift)%256,s,int(v*dim)) if s>35 else (h,s,v) for h,s,v in hsv.getdata()]
    image=Image.new("HSV",hsv.size);image.putdata(pixels)
    image.convert("RGB").save(icon_dir/("toxicgram_icon_"+name+".png"))
english={
    "AppName":"Powergram","AppNameBeta":"Powergram Dev",
    "YourPhone":"Your Powergram number","StartText":"Enter the virtual number issued by your existing Toxicgram registration bot.",
    "StartTextPasskey":"Enter the virtual number issued by your existing Toxicgram registration bot.",
    "SentAppCode":"Enter the six-digit code from your existing Toxicgram registration bot. Use /code in the bot to request it.",
    "SentAppCodeWithPhone":"Enter the six-digit Powergram bot code for %1$s.",
    "SentAppCodeTitle":"Check your existing Toxicgram registration bot",
}
russian={
    "AppName":"Powergram","AppNameBeta":"Powergram Dev",
    "YourPhone":"Ваш номер Powergram","StartText":"Введите виртуальный номер, полученный в регистрационном боте Toxicgram.",
    "StartTextPasskey":"Введите виртуальный номер, полученный в регистрационном боте Toxicgram.",
    "SentAppCode":"Введите шестизначный код регистрационного бота Toxicgram. Для нового кода отправьте боту /code.",
    "SentAppCodeWithPhone":"Введите шестизначный код регистрационного бота Toxicgram для %1$s.",
    "SentAppCodeTitle":"Проверьте сообщения регистрационного бота Toxicgram",
}
for f in root.glob("src/main/res/values*/strings.xml"):
    s=f.read_text(encoding="utf-8")
    mapping=russian if f.parent.name=="values-ru" else english if f.parent.name=="values" else {"AppName":"Powergram","AppNameBeta":"Powergram Dev"}
    s=re.sub(r"\bToxicgram\b","Powergram",s)
    s=s.replace("Toxic Stars","Power Stars").replace("Toxic Premium","Power Premium")
    for k,v in mapping.items():
        s=re.sub(r'(<string name="'+k+r'"[^>]*>).*?(</string>)',lambda m:m.group(1)+v+m.group(2),s,flags=re.S)
    f.write_text(s,encoding="utf-8")
for f in [root/"config/release/AndroidManifest_standalone.xml",root/"src/main/AndroidManifest.xml"]:
    if not f.exists():continue
    s=f.read_text(encoding="utf-8")
    s=re.sub(r'android:(icon|roundIcon)="@mipmap/[^"]+"',r'android:\1="@drawable/toxicgram_launcher_image"',s)
    # Keep distinct launchers for the six existing activity aliases.
    def icon_alias(m):
        block=m.group(0)
        names={"DefaultIcon":"toxicgram_launcher_image","VintageIcon":"toxicgram_icon_vintage","AquaIcon":"toxicgram_icon_aqua","PremiumIcon":"toxicgram_icon_premium","TurboIcon":"toxicgram_icon_turbo","NoxIcon":"toxicgram_icon_nox"}
        for key,asset in names.items():
            if 'org.telegram.messenger.'+key+'"' in block:
                block=re.sub(r'\s+android:(?:icon|roundIcon)="[^"]+"','',block)
                block=block.replace("<activity-alias",f'<activity-alias android:icon="@drawable/{asset}" android:roundIcon="@drawable/{asset}"',1)
                break
        return block
    s=re.sub(r'<activity-alias\b.*?</activity-alias>',icon_alias,s,flags=re.S)
    s=re.sub(r'(<meta-data\s+android:name="com.google.android.maps.v2.API_KEY"\s+android:value=")[^"]*(")',r'\1\2',s)
    if "firebase_messaging_auto_init_enabled" not in s:
        s=re.sub(r'(<application\b[^>]*>)',r'\1\n        <meta-data android:name="firebase_messaging_auto_init_enabled" android:value="false" />\n        <meta-data android:name="firebase_analytics_collection_enabled" android:value="false" />',s,count=1,flags=re.S)
    f.write_text(s,encoding="utf-8")
# The plugin expects a google-services file; use deliberately nonfunctional placeholders.
# Never use Telegram's Firebase project or credentials.
packages=["com.powergram.original","com.powergram.original.web","com.powergram.original.beta","org.telegram.messenger","org.telegram.messenger.web","org.telegram.messenger.beta"]
config={"project_info":{"project_number":"000000000000","project_id":"toxicgram-offline-build","storage_bucket":"toxicgram-offline-build.invalid"},"client":[{"client_info":{"mobilesdk_app_id":"1:000000000000:android:0000000000000000","android_client_info":{"package_name":p}},"api_key":[{"current_key":"disabled-local-build-placeholder"}]} for p in packages],"configuration_version":"1"}
for f in Path(".").glob("TMessagesProj*/google-services.json"):
    f.write_text(json.dumps(config),encoding="utf-8")

# Virtual Stars are not Google Play/Telegram billing. Keep the original settings row,
# and open a read-only real balance screen instead of the external top-up flow.
profile=root/"src/main/java/org/telegram/ui/ProfileActivity.java"
src=profile.read_text(encoding="utf-8")
old="if (getMessagesController().starsPurchaseAvailable()) {\n                    starsRow = rowCount++;"
new="if (org.telegram.tgnet.ToxicgramRpc.ENABLED || getMessagesController().starsPurchaseAvailable()) {\n                    starsRow = rowCount++;"
if old in src:
    src=src.replace(old,new,1)
elif new not in src:
    raise RuntimeError('Stars row patch target not found in ProfileActivity.java')
old="                presentFragment(new StarsIntroActivity());"
new="""                if (org.telegram.tgnet.ToxicgramRpc.ENABLED) {
                    org.telegram.ui.Stars.StarsController.getInstance(currentAccount).getBalance(true, () -> {
                        if (getParentActivity() == null) return;
                        new org.telegram.ui.ActionBar.AlertDialog.Builder(getParentActivity())
                            .setTitle("Power Stars")
                            .setMessage("⭐ " + org.telegram.ui.Stars.StarsController.getInstance(currentAccount).getBalance().amount + "\\nВиртуальный баланс Powergram. /ref в боте — награды за приглашения.")
                            .setPositiveButton("OK", null).show();
                    }, true);
                } else {
                    presentFragment(new StarsIntroActivity());
                }"""
if new not in src and new.replace('Power Stars','Toxic Stars').replace('баланс Powergram','баланс Toxicgram') not in src:
    if old not in src:
        raise RuntimeError('Stars click patch target not found in ProfileActivity.java')
    src=src.replace(old,new,1)
src=src.replace("LocaleController.getString(R.string.MenuTelegramStars), c.balanceAvailable()", '(org.telegram.tgnet.ToxicgramRpc.ENABLED ? "Power Stars" : LocaleController.getString(R.string.MenuTelegramStars)), c.balanceAvailable()',1)
profile.write_text(src,encoding="utf-8")

# Brand only known user-facing text; keep the wire protocol, plugin API, and internal class names intact.
for name in ["ProfileActivity.java","ToxicExtrasActivity.java","ToxicRewardsActivity.java"]:
    target=root/"src/main/java/org/telegram/ui"/name
    data=target.read_text(encoding="utf-8")
    data=data.replace("Настройки Toxicgram","Настройки Powergram").replace("Toxic Stars","Power Stars").replace("Toxic Premium","Power Premium").replace("Виртуальный баланс Toxicgram","Виртуальный баланс Powergram")
    target.write_text(data,encoding="utf-8")
