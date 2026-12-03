#!/usr/bin/env python3
"""Brand the pinned exteraGram source without modifying MTProto or login."""
import os, re, json, shutil
from pathlib import Path
from PIL import Image, ImageOps

src=Path("upstream")
app=src/"TMessagesProj"
pkg="com.powergram.official"

def edit(path,fn):
    path.write_text(fn(path.read_text(encoding="utf-8")),encoding="utf-8")
def require_replace(text,old,new):
    if text.count(old)!=1:
        raise RuntimeError("Unexpected upstream anchor: "+old[:100])
    return text.replace(old,new,1)

edit(src/"gradle.properties",lambda s:require_replace(s,"APP_PACKAGE=com.exteragram.messenger","APP_PACKAGE="+pkg))
# Keep the original API protocol version; only the app label is changed.
for p in (app/"src/main/res").glob("values*/extera.xml"):
    def replace_strings(s):
        for key in ["exteraAppName","Preferences"]:
            def repl(m):
                return m.group(1)+("Powergram" if key=="exteraAppName" else m.group(2).replace("exteraGram","Powergram"))+m.group(3)
            s=re.sub(r'(<string name="'+key+r'"[^>]*>)(.*?)(</string>)',repl,s,flags=re.S)
        return s
    edit(p,replace_strings)
for p in (app/"src/main/res").glob("values*/strings.xml"):
    edit(p,lambda s:re.sub(r'(<string name="AppName(?:Beta)?"[^>]*>).*?(</string>)',r'\1Powergram\2',s,flags=re.S))

# Use the approved Powergram launcher art; do not use exteraGram branding as ours.
image=Image.open("official/powergram-icon.webp").convert("RGBA")
res=app/"src/main/res"
# Native launcher resources: 48dp legacy, 108dp adaptive with 66dp safe zone.
from PIL import ImageChops
image=ImageOps.exif_transpose(image)
rgb=image.convert("RGB")
edge=[rgb.getpixel((x,y)) for x,y in [(0,0),(rgb.width-1,0),(0,rgb.height-1),(rgb.width-1,rgb.height-1)]]
bg=tuple(sorted(p[i] for p in edge)[1] for i in range(3))
if max(bg)-min(bg)<25 or max(bg)<80:
    bg=(255,129,10)
for density,scale in [("mdpi",1),("hdpi",1.5),("xhdpi",2),("xxhdpi",3),("xxxhdpi",4)]:
    folder=res/("mipmap-"+density)
    folder.mkdir(parents=True,exist_ok=True)
    size=round(108*scale)
    safe=round(64*scale)
    art=ImageOps.contain(image,(safe,safe),Image.Resampling.LANCZOS)
    canvas=Image.new("RGBA",(size,size),bg+(255,))
    canvas.alpha_composite(art,((size-art.width)//2,(size-art.height)//2))
    canvas.save(folder/"powergram_adaptive_art.png")
    # Theme mask derived from the artwork, excluding its background.
    diff=ImageChops.difference(art.convert("RGB"),Image.new("RGB",art.size,bg))
    channels=diff.split()
    mask=ImageChops.lighter(ImageChops.lighter(channels[0],channels[1]),channels[2]).point(lambda x:max(0,min(255,(x-35)*3)))
    mask=ImageChops.multiply(mask,art.getchannel("A"))
    mono=Image.new("RGBA",(size,size))
    glyph=Image.new("RGBA",art.size,(255,255,255,255))
    glyph.putalpha(mask)
    mono.alpha_composite(glyph,((size-art.width)//2,(size-art.height)//2))
    mono.save(folder/"powergram_mono.png")
    legacy=ImageOps.fit(canvas,(round(48*scale),round(48*scale)),method=Image.Resampling.LANCZOS,bleed=0.15)
    legacy.save(folder/"powergram_launcher.png")
    legacy.save(folder/"powergram_launcher_round.png")
values=res/"values"/"powergram_launcher_colors.xml"
values.write_text('<resources><color name="powergram_launcher_background">#%02x%02x%02x</color></resources>' % bg,encoding="utf-8")
for version in (26,33):
    folder=res/("mipmap-anydpi-v"+str(version))
    folder.mkdir(parents=True,exist_ok=True)
    xml='<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/powergram_launcher_background"/><foreground android:drawable="@mipmap/powergram_adaptive_art"/>'
    if version>=33:
        xml+='<monochrome android:drawable="@mipmap/powergram_mono"/>'
    xml+='</adaptive-icon>'
    for name in ("powergram_launcher","powergram_launcher_round"):
        (folder/(name+".xml")).write_text(xml,encoding="utf-8")
manifest=app/"src/main/AndroidManifest.xml"
def app_manifest(s):
    s=require_replace(s,'android:label="@string/exteraAppName"','android:label="@string/exteraAppName"\n        android:icon="@mipmap/powergram_launcher"\n        android:roundIcon="@mipmap/powergram_launcher_round"')
    s=require_replace(s,'android:allowBackup="true"','android:allowBackup="false"')
    s=require_replace(s,'<meta-data\n            android:name="com.google.android.maps.v2.API_KEY"','<meta-data android:name="firebase_messaging_auto_init_enabled" android:value="false" />\n        <meta-data android:name="firebase_analytics_collection_enabled" android:value="false" />\n        <meta-data android:name="firebase_crashlytics_collection_enabled" android:value="false" />\n        <meta-data\n            android:name="com.google.android.maps.v2.API_KEY"')
    return s
edit(manifest,app_manifest)
# Debug's higher-priority manifest also defines the launcher icons.
# Keep both manifests identical to avoid an Android manifest merger conflict.
debug_manifest=app/"config/debug/AndroidManifest.xml"
def debug_app_manifest(s):
    s=require_replace(s,'android:icon="@mipmap/ic_launcher_beta"','android:icon="@mipmap/powergram_launcher"')
    s=require_replace(s,'android:roundIcon="@mipmap/ic_launcher_beta"','android:roundIcon="@mipmap/powergram_launcher_round"')
    return s
edit(debug_manifest,debug_app_manifest)
# Keep alias names and registry synchronized. Android allows alias class names
# independent of the installed package; only component namespace is changed.
aliases=app/"src/main/AndroidManifest-appicons.xml"
def alias_manifest(s):
    s=s.replace('android:name="com.exteragram.messenger.','android:name="'+pkg+'.')
    def default(m):
        return m.group(0).replace('<activity-alias','<activity-alias android:icon="@mipmap/powergram_launcher" android:roundIcon="@mipmap/powergram_launcher_round"',1)
    return re.sub(r'<activity-alias\s+android:name="'+re.escape(pkg)+r'\.DefaultIcon".*?</activity-alias>',default,s,count=1,flags=re.S)
edit(aliases,alias_manifest)
registry=app/"src/main/java/com/exteragram/messenger/appicons/GeneratedAppIcons.java"
edit(registry,lambda s:re.sub(r'"com\.exteragram\.messenger\.([A-Za-z0-9_]+Icon)"',lambda m:'"'+pkg+'.'+m.group(1)+'"',s))
# Default adaptive icon and preview reuse the same art, padded into safe zone.
icons=app/"src/main/res-appicons"
for density,size in [("mdpi",108),("hdpi",162),("xhdpi",216),("xxhdpi",324),("xxxhdpi",432)]:
    folder=icons/("mipmap-"+density)
    if not folder.exists():continue
    canvas=Image.new("RGBA",(size,size),(255,129,10,255))
    fit=ImageOps.contain(image,(int(size*.70),int(size*.70)),Image.Resampling.LANCZOS)
    canvas.alpha_composite(fit,((size-fit.width)//2,(size-fit.height)//2))
    canvas.save(folder/"ic_launcher_foreground.webp",lossless=True)
    for name in ["ic_launcher.webp","ic_launcher_round.webp"]:
        if (folder/name).exists():
            ImageOps.fit(image,(size,size)).save(folder/name,lossless=True)
edit(res/"values/colors.xml",lambda s:require_replace(s,'<color name="ic_background">#E83030</color>','<color name="ic_background">#FF810A</color>'))

prefs=app/"src/main/java/com/exteragram/messenger/preferences/MainPreferencesActivity.kt"
def preferences(s):
    s=require_replace(s,'items.add(uButton(PreferenceItem.SOURCE_CODE, getString(R.string.SourceCode), R.drawable.msg_delete, "GitHub", showDivider = false, linkAlias = "sourceCode"))','items.add(uButton(PreferenceItem.SOURCE_CODE, "Based on exteraGram", R.drawable.msg_delete, showDivider = false, linkAlias = "sourceCode"))')
    s=require_replace(s,'PreferenceItem.HEADER_CELL -> if (!BuildVars.PM_BUILD) (parentActivity as? LaunchActivity)?.checkAppUpdate(true)','PreferenceItem.HEADER_CELL -> Browser.openUrl(parentActivity, "https://github.com/exteraSquad/exteraGram")')
    # Required attribution is retained; no fork is presented as endorsed by exteraGram.
    return s
edit(prefs,preferences)
# PowerNFT entry point. Keep the upstream plugin ID and author intact.
# The supplied Chimera 1.1.4 EAF is not a native .plugin and must not be
# auto-executed or disguised as one. Route only an already installed plugin.
def powernft_preferences(s):
    s=require_replace(s,'        SOURCE_CODE;', '        SOURCE_CODE,\n        POWERNFT;')
    s=require_replace(s,'        items.add(uButton(PreferenceItem.OTHER_CATEGORY, getString(R.string.LocalOther), R.drawable.msg_fave, linkAlias = "other"))',
        '        items.addIf(PluginsController.isPluginEngineSupported(), uButton(PreferenceItem.POWERNFT, "PowerNFT", R.drawable.msg_plugins))\n        items.add(uButton(PreferenceItem.OTHER_CATEGORY, getString(R.string.LocalOther), R.drawable.msg_fave, linkAlias = "other"))')
    s=require_replace(s,'            PreferenceItem.PLUGINS_CATEGORY -> presentFragment(PluginsActivity())',
        '''            PreferenceItem.PLUGINS_CATEGORY -> presentFragment(PluginsActivity())
            PreferenceItem.POWERNFT -> {
                val plugin = PluginsController.getInstance().plugins.values.firstOrNull {
                    it.getId() == "chimeranft" || it.getId() == "chimeranft_dex"
                }
                if (plugin != null && plugin.isEnabled()) {
                    PluginsController.openPluginSettings(plugin.getId())
                } else {
                    val activity = parentActivity ?: return
                    showDialog(org.telegram.ui.ActionBar.AlertDialog.Builder(activity)
                        .setTitle("PowerNFT")
                        .setMessage(getString(R.string.PowerNftUnavailable))
                        .setPositiveButton(getString(R.string.Plugins)) { _, _ ->
                            presentFragment(PluginsActivity())
                        }
                        .setNegativeButton(getString(R.string.Cancel), null)
                        .create())
                }
            }''')
    return s
edit(prefs,powernft_preferences)
for locale,message in [
    ("values", "PowerNFT is a local profile-customization feature based on Chimera NFT by @ChimeraDevelopers. A compatible, verified plugin must be installed and enabled first. The supplied EAF package is not supported by this plugin engine. Visual assets are not real Telegram assets."),
    ("values-ru", "PowerNFT — локальное оформление профиля на основе Chimera NFT от @ChimeraDevelopers. Сначала требуется установить и включить совместимый проверенный плагин. Формат EAF не поддерживается текущим движком. Визуальные активы не являются настоящими активами Telegram."),
]:
    folder=res/locale
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"powernft.xml").write_text('<resources><string name="PowerNftUnavailable">'+message+'</string></resources>',encoding="utf-8")
# Display the PowerNFT brand in the plugin manager without rewriting the
# original identity, version, author, update metadata, or compiled payload.
plugin_model=app/"src/full/java/com/exteragram/messenger/plugins/Plugin.kt"
edit(plugin_model,lambda s:require_replace(s,'    fun getName(): String = name',
    '    fun getName(): String = if (id == "chimeranft" || id == "chimeranft_dex") "PowerNFT" else name'))

updater=app/"src/main/java/com/exteragram/messenger/updater/UpdaterUtils.java"
def disable_upstream_updater(s):
    a=s.index("        RemoteUtils.getMessages(",s.index("public static void getAppUpdate("))
    b=s.index("\n    }\n\n    private static TLRPC.TL_help_appUpdate parseUpdateResponse",a)
    return s[:a]+'''        var error = new TLRPC.TL_error();
        error.text = "NO_UPDATE_METADATA";
        callback.run(new TLRPC.TL_help_appUpdate(), error);'''+s[b:]
edit(updater,disable_upstream_updater)

# No reuse of another developer's Firebase project. Push/maps need separate keys.
stub={"project_info":{"project_number":"000000000000","project_id":"powergram-local","storage_bucket":"powergram-local.invalid"},"client":[{"client_info":{"mobilesdk_app_id":"1:000000000000:android:0000000000000000","android_client_info":{"package_name":pkg}},"api_key":[{"current_key":"disabled-local-build-placeholder"}]}],"configuration_version":"1"}
for p in src.rglob("google-services.json"):
    p.write_text(json.dumps(stub),encoding="utf-8")
# The only application API credentials are supplied via the workflow's secret environment.
api_id=os.environ.get("TELEGRAM_API_ID","").strip()
api_hash=os.environ.get("TELEGRAM_API_HASH","").strip()
if not api_id.isdecimal() or not re.fullmatch(r"[a-fA-F0-9]{32}",api_hash):
    raise SystemExit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH as repository Actions secrets")
sign=os.environ["SIGN_PASSWORD"]
if not re.fullmatch(r"[a-zA-Z0-9]+",sign):raise SystemExit("Signing password must be alphanumeric for this build")
(src/"API_KEYS").write_text(f'APP_ID = {api_id}\nAPP_HASH = "{api_hash}"\nMAPS_V2_API = \nSIGNING_KEY_ALIAS = powergram\nSIGNING_KEY_PASSWORD = {sign}\nSIGNING_KEY_STORE_PASSWORD = {sign}\n',encoding="utf-8")
(src/"API_KEYS").chmod(0o600)
print("Powergram source preparation passed; secrets not printed.")
