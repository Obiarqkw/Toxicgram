#!/usr/bin/env python3
"""Prepare original Telegram sources for an isolated Powergram development build."""
import json
from pathlib import Path
import re

root=Path("TMessagesProj")
# Recolor the approved artwork, retaining the white emblem and shading.
from PIL import Image
icon_dir=root/"src/main/res/drawable-nodpi"
# User-provided orange Powergram artwork, resized for launcher use.
import hashlib
art=Path("scripts/powergram-icon.webp").read_bytes()
assert hashlib.sha256(art).hexdigest()=="dcd6ec63bbe11fe1d1449db68d510009e04d57db57556dc4475ae7a02e406bf5"
(icon_dir/"toxicgram_launcher_image.webp").write_bytes(art)
source=Image.open(icon_dir/"toxicgram_launcher_image.webp").convert("RGB")
hsv=source.convert("HSV")
for name,shift,dim in [("vintage",100,1),("aqua",46,1),("premium",148,1),("turbo",190,1),("nox",0,0.43)]:
    pixels=[((h+shift)%256,s,int(v*dim)) if s>35 else (h,s,v) for h,s,v in hsv.getdata()]
    image=Image.new("HSV",hsv.size);image.putdata(pixels)
    image.convert("RGB").save(icon_dir/("toxicgram_icon_"+name+".png"))
english={
    "AppName":"Powergram","AppNameBeta":"Powergram Dev",
    "YourPhone":"Your Powergram number","StartText":"Enter the virtual number issued by your Powergram registration bot.",
    "StartTextPasskey":"Enter the virtual number issued by your Powergram registration bot.",
    "SentAppCode":"Enter the six-digit code from your Powergram registration bot. Use /code in the bot to request it.",
    "SentAppCodeWithPhone":"Enter the six-digit Powergram bot code for %1$s.",
    "SentAppCodeTitle":"Check your Powergram registration bot",
}
russian={
    "AppName":"Powergram","AppNameBeta":"Powergram Dev",
    "YourPhone":"Ваш номер Powergram","StartText":"Введите виртуальный номер, полученный в регистрационном боте Powergram.",
    "StartTextPasskey":"Введите виртуальный номер, полученный в регистрационном боте Powergram.",
    "SentAppCode":"Введите шестизначный код регистрационного бота Powergram. Для нового кода отправьте боту /code.",
    "SentAppCodeWithPhone":"Введите шестизначный код регистрационного бота Powergram для %1$s.",
    "SentAppCodeTitle":"Проверьте сообщения регистрационного бота Powergram",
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

# Brand visible settings and plugin captions; don't rename plugin module/API identifiers.
for name in ["ToxicPluginsActivity.java","ToxicPythonActivity.java","SettingsActivity.java","LaunchActivity.java"]:
    target=root/"src/main/java/org/telegram/ui"/name
    data=target.read_text(encoding="utf-8")
    data=data.replace("Настройки Toxicgram","Настройки Powergram").replace("Toxic Stars","Power Stars").replace("Toxic Premium","Power Premium").replace("Toxicgram Plugin API","Powergram Plugin API").replace("формате Toxicgram API","формате Powergram API").replace("манифест Toxicgram API","манифест Powergram API")
    target.write_text(data,encoding="utf-8")

# Powergram preferences and native hooks, inspired by the supplied Flashgram screenshots.
java=root/"src/main/java/org/telegram"
def patch_once(path,old,new):
    target=java/path
    text=target.read_text(encoding="utf-8")
    if new in text:return
    if text.count(old)!=1:raise RuntimeError("Powergram patch anchor mismatch: "+path+" "+old[:100])
    target.write_text(text.replace(old,new,1),encoding="utf-8")

(java/"messenger/PowergramSettings.java").write_text("""package org.telegram.messenger;
import android.content.Context;
import android.content.SharedPreferences;
public final class PowergramSettings {
    private PowergramSettings() {}
    private static SharedPreferences prefs() {
        return ApplicationLoader.applicationContext.getSharedPreferences("powergram_display_v1", Context.MODE_PRIVATE);
    }
    public static boolean enabled(String key) { return prefs().getBoolean(key,"ios_transitions".equals(key)); }
    public static void set(String key,boolean value) { prefs().edit().putBoolean(key,value).apply(); }
    public static String title() { return prefs().getString("title","Powergram"); }
    public static void setTitle(String value) { prefs().edit().putString("title",value).apply(); }
    public static String messageTime(long millis) {
        LocaleController lc=LocaleController.getInstance();
        return (enabled("seconds") ? lc.getFormatterDayWithSeconds() : lc.getFormatterDay()).format(millis);
    }
}
""",encoding="utf-8")

patch_once("messenger/LocaleController.java",
    "    public static String formatShortNumber(int number, int[] rounded) {\n",
    """    public static String formatShortNumber(int number, int[] rounded) {
        if (PowergramSettings.enabled("exact_counts")) {
            if (rounded != null && rounded.length > 0) rounded[0] = number;
            return formatNumber(number, ' ');
        }
""")
patch_once("messenger/LocaleController.java",
    "    public static String formatDateOnline(long date, boolean[] madeShorter) {\n        try {",
    """    public static String formatDateOnline(long date, boolean[] madeShorter) {
        try {
            if (PowergramSettings.enabled("relative_seen") && date > 0) {
                long age = System.currentTimeMillis() / 1000L - date;
                if (age >= 60 && age < 86400) {
                    String relative = age < 3600
                        ? formatPluralString("MinutesAgo", (int)(age / 60))
                        : formatPluralString("HoursAgo", (int)(age / 3600));
                    return formatString(R.string.LastSeenFormatted, relative);
                }
            }""")
p=java/"ui/Cells/ChatMessageCell.java"
src=p.read_text(encoding="utf-8")
a=src.index("    public static String timeString(MessageObject current")
z=src.index("    void measureTime(",a)
part=src[a:z].replace("LocaleController.getInstance().getFormatterDay().format(","org.telegram.messenger.PowergramSettings.messageTime(").replace('return getString(R.string.EditedMessage) + " " +','return (org.telegram.messenger.PowergramSettings.enabled("edit_icon") ? "✎" : getString(R.string.EditedMessage)) + " " +')
p.write_text(src[:a]+part+src[z:],encoding="utf-8")
patch_once("ui/Cells/ChatMessageCell.java","    protected boolean checkNeedDrawShareButton(MessageObject messageObject) {\n",
    '    protected boolean checkNeedDrawShareButton(MessageObject messageObject) {\n        if (org.telegram.messenger.PowergramSettings.enabled("hide_share")) return false;\n')
patch_once("ui/ChatActivity.java","            public void onScrollStateChanged(RecyclerView recyclerView, int newState) {\n                if (newState == RecyclerView.SCROLL_STATE_IDLE) {",
    """            public void onScrollStateChanged(RecyclerView recyclerView, int newState) {
                if (newState == RecyclerView.SCROLL_STATE_DRAGGING && org.telegram.messenger.PowergramSettings.enabled("hide_keyboard_scroll") && isKeyboardVisible() && getParentActivity() != null && getParentActivity().getCurrentFocus() != null) {
                    AndroidUtilities.hideKeyboard(getParentActivity().getCurrentFocus());
                }
                if (newState == RecyclerView.SCROLL_STATE_IDLE) {""")
patch_once("ui/DialogsActivity.java",
    "                ssb.setSpan(new ImageSpan(logoDrawable), 0, ssb.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);\n                actionBar.setTitle(ssb, statusDrawable);",
    "                actionBar.setTitle(org.telegram.messenger.PowergramSettings.title(), statusDrawable);")
patch_once("ui/DialogsActivity.java","        updateToxicPrivacyCover();\n        if (dialogStoriesCell != null) {",
    """        updateToxicPrivacyCover();
        if (!onlySelect && folderId == 0 && communityId == 0 && !searching && actionBar != null && statusDrawable != null) {
            actionBar.setTitle(org.telegram.messenger.PowergramSettings.title(), statusDrawable);
        }
        updateFloatingButtonVisibility(false);
        if (dialogStoriesCell != null) {""")
patch_once("ui/DialogsActivity.java","            floatingButton3.setButtonVisible(isVisible, animated);",
    '            floatingButton3.setButtonVisible(isVisible && (onlySelect || !org.telegram.messenger.PowergramSettings.enabled("hide_fab")), animated);')

# Fail early if the relative-last-seen localization contract ever changes.
import xml.etree.ElementTree as ET
resource_names={element.attrib.get("name") for element in ET.parse(root/"src/main/res/values/strings.xml").getroot()}
required={"LastSeenFormatted","MinutesAgo_one","MinutesAgo_other","HoursAgo_one","HoursAgo_other"}
missing=required-resource_names
if missing:raise RuntimeError("Missing Powergram localization resources: "+", ".join(sorted(missing)))


# Reuse native glass navigation and keep the original pager/account routing intact.
patch_once("ui/MainTabsActivity.java",
    "        tabsView.setMaxWidth(dp(328 + DialogsActivity.MAIN_TABS_MARGIN * 2));",
    "        tabsView.setMaxWidth(dp(420 + DialogsActivity.MAIN_TABS_MARGIN * 2));")
patch_once("ui/MainTabsActivity.java",
    "        tabs[INDEX_CHATS].setOnLongClickListener(this::openFoldersSelector);",
    """        for (GlassTabView tab : tabs) {
            if (tab != null) tab.setTextSizeDp(11f);
        }
        tabs[INDEX_CHATS].setOnLongClickListener(this::openFoldersSelector);""")

# iOS-style horizontal page transitions, respecting existing animation opt-outs
# and leaving preview/custom transitions untouched.
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                float duration = preview && open ? 190.0f : 150.0f;",
    """                final boolean ios = !preview && org.telegram.messenger.PowergramSettings.enabled("ios_transitions");
                float duration = ios ? 270.0f : (preview && open ? 190.0f : 150.0f);""")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                    interpolated = decelerateInterpolator.getInterpolation(animationProgress);",
    "                    interpolated = ios ? CubicBezierInterpolator.EASE_OUT_QUINT.getInterpolation(animationProgress) : decelerateInterpolator.getInterpolation(animationProgress);")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                    containerView.setAlpha(clampedInterpolated);",
    "                    containerView.setAlpha(ios ? 1f : clampedInterpolated);")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                        containerView.setTranslationX(dp(48) * (1.0f - interpolated));",
    "                        containerView.setTranslationX((ios ? getWidth() : dp(48)) * (1.0f - interpolated));")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                    containerViewBack.setAlpha(clampedReverseInterpolated);",
    "                    containerViewBack.setAlpha(ios ? 1f : clampedReverseInterpolated);")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                        containerViewBack.setTranslationX(dp(48) * interpolated);",
    "                        containerViewBack.setTranslationX((ios ? getWidth() : dp(48)) * interpolated);")
patch_once("ui/ActionBar/ActionBarLayout.java",
    "                        containerView.setTranslationX(48.0f);",
    "                        containerView.setTranslationX(org.telegram.messenger.PowergramSettings.enabled(\"ios_transitions\") ? getWidth() : 48.0f);")

# Keep the account settings wording branded; the existing balance/actions remain connected.
for old,new in [
    ('R.drawable.settings_premium, getString(R.string.TelegramPremium)', 'R.drawable.settings_premium, "Power Premium"'),
    ('R.drawable.settings_stars, getString(R.string.TelegramStars)', 'R.drawable.settings_stars, "Power Stars"'),
    ('R.drawable.settings_business, getString(R.string.TelegramBusiness)', 'R.drawable.settings_business, "Powergram Business"'),
]:
    patch_once("ui/SettingsActivity.java",old,new)
