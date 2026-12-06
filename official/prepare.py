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
# PowerNFT: independent local profile collection, no EAF/native payload.
powernft_class = app/"src/main/java/com/exteragram/messenger/preferences/PowerNftActivity.kt"
powernft_class.write_text(r'''
package com.exteragram.messenger.preferences

import android.content.Context
import android.view.View
import android.widget.EditText
import android.text.InputType
import org.telegram.messenger.R
import org.telegram.messenger.UserConfig
import org.telegram.ui.ActionBar.AlertDialog
import org.telegram.ui.Components.UItem
import org.telegram.ui.Components.UniversalAdapter
import java.util.ArrayList
import java.util.Locale

class PowerNftActivity : BasePreferencesActivity() {
    private val ru get() = Locale.getDefault().language == "ru"
    private fun tr(r: String, e: String): String = if (ru) r else e
    private val prefs get() = requireNotNull(parentActivity).getSharedPreferences(
        "powernft_" + UserConfig.getInstance(currentAccount).getClientUserId(), Context.MODE_PRIVATE)
    private data class Gift(val name: String, val emoji: String)
    private val gifts = listOf(
        Gift("Plush Pepe", "🐸"), Gift("Durov's Cap", "🧢"),
        Gift("Heart Locket", "💝"), Gift("Precious Peach", "🍑"),
        Gift("Astral Shard", "💎"), Gift("Toy Bear", "🧸"),
        Gift("Swiss Watch", "⌚"), Gift("Jelly Bunny", "🐰"),
        Gift("Diamond Ring", "💍"), Gift("Sakura Flower", "🌸"),
        Gift("Jester Hat", "🎭"), Gift("Lol Pop", "🍭"))
    private val owned get() = prefs.getStringSet("gifts", emptySet())?.toSet() ?: emptySet()
    private fun refresh() { listView.adapter?.update(true) }
    override fun getTitle() = "PowerNFT"
    override fun fillItems(items: ArrayList<UItem>, adapter: UniversalAdapter) {
        if (parentActivity == null) return
        val enabled = prefs.getBoolean("enabled", true)
        items.add(UItem.asHeader("PowerNFT Studio"))
        items.add(UItem.asButton(18, tr("Открыть Studio", "Open Studio"), tr("Коллекция · Маркет · Профиль", "Collection · Market · Profile")))
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Локальная коллекция • не активы Telegram", "Local collection • not Telegram assets")))
        items.add(UItem.asRippleCheck(1, tr("Включить предпросмотр", "Enable preview")).setChecked(enabled))
        items.add(UItem.asButton(2, tr("Предпросмотр профиля", "Profile preview")))
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Оформление", "Customization")))
        items.add(UItem.asButton(3, tr("Псевдоним", "Display alias"), prefs.getString("alias", "") ?: ""))
        items.add(UItem.asButton(4, tr("Тестовые звёзды", "Demo Stars"), prefs.getLong("stars", 0).toString()))
        items.add(UItem.asButton(5, tr("Тестовые GRAM", "Demo GRAM"), prefs.getLong("gram", 0).toString()))
        items.add(UItem.asRippleCheck(6, tr("Декоративная Premium-метка", "Decorative Premium label")).setChecked(prefs.getBoolean("premium", false)))
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Синхронизация PowerNFT", "PowerNFT sync")))
        items.add(UItem.asButton(9, tr("Подключить через бота", "Connect via bot"),
            if (securePrefs.contains("token")) tr("Подключено", "Connected") else tr("Не подключено", "Not connected")))
        if (securePrefs.contains("pending_code")) {
            items.add(UItem.asButton(10, tr("Проверить подтверждение", "Check approval"), securePrefs.getString("pending_code", "")?.takeLast(6) ?: ""))
            items.add(UItem.asButton(13, tr("Отменить запрос", "Cancel request")))
        }
        items.add(UItem.asButton(11, tr("Опубликовать коллекцию", "Publish collection")))
        items.add(UItem.asButton(12, tr("Скрыть коллекцию", "Unpublish collection")))
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Конструктор NFT", "NFT designer")))
        items.add(UItem.asButton(14, tr("Создать NFT из каталога", "Create NFT from catalog")))
        items.add(UItem.asButton(15, tr("Создать по ссылке NFT", "Create from NFT link")))
        items.add(UItem.asButton(16, tr("Мои коллекционные дизайны", "My collectible designs"), PowerNftDesigns.local(this).length().toString()))
        items.add(UItem.asButton(17, tr("Панель администратора", "Admin panel")))
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Оригинальные модели • публичный просмотр", "Original models • public preview")))
        items.add(UItem.asButton(8, tr("Добавить NFT по ссылке", "Add NFT by link")))
        publicSlugs().forEachIndexed { index, slug ->
            items.add(UItem.asButton(200 + index, slug, tr("Просмотр", "Preview")))
        }
        items.add(UItem.asShadow())
        items.add(UItem.asHeader(tr("Коллекция", "Collection") + " • " + owned.size + "/" + gifts.size))
        gifts.forEachIndexed { index, gift ->
            items.add(UItem.asButton(100 + index, gift.emoji + " " + gift.name, if (gift.name in owned) "✓" else "+"))
        }
        items.add(UItem.asShadow())
        items.add(UItem.asButton(7, tr("Сбросить локальные данные", "Reset local data")))
    }
    private fun message(text: String) {
        val activity = parentActivity ?: return
        showDialog(AlertDialog.Builder(activity).setTitle("PowerNFT").setMessage(text)
            .setPositiveButton(tr("Закрыть", "Close"), null).create())
    }
    private val securePrefs get() = requireNotNull(parentActivity).getSharedPreferences(
        "powernft_auth_" + UserConfig.getInstance(currentAccount).getClientUserId(), Context.MODE_PRIVATE)
    private var authBusy = false
    private var polling = false
    private var pollGeneration = 0
    private fun clearPending() {
        pollGeneration++
        securePrefs.edit().remove("pending_code").remove("pending_proof").remove("pending_until").apply()
        refresh()
    }
    private fun startBotAuth() {
        if (authBusy) return
        val activity = parentActivity ?: return
        val uid = UserConfig.getInstance(currentAccount).getClientUserId()
        if (uid <= 0) { message(tr("Сначала войдите в Telegram.", "Sign into Telegram first.")); return }
        val account = currentAccount
        val store = securePrefs
        val bytes = ByteArray(32).also { java.security.SecureRandom().nextBytes(it) }
        val proof = android.util.Base64.encodeToString(bytes, android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING)
        clearPending()
        authBusy = true
        Thread {
            val result = try { PowerNftSync.request("POST", "/v1/bot-auth/start", proof,
                org.json.JSONObject().put("id", uid)) } catch (e: Exception) { null }
            org.telegram.messenger.AndroidUtilities.runOnUIThread {
                authBusy = false
                if (parentActivity == null || isFinished || currentAccount != account ||
                    UserConfig.getInstance(account).getClientUserId() != uid) return@runOnUIThread
                val code = result?.optString("code") ?: ""
                if (!code.matches(Regex("[A-Za-z0-9_-]{32}"))) {
                    message(tr("Не удалось создать запрос. Проверьте подключение.", "Could not create request. Check connection.")); return@runOnUIThread
                }
                store.edit().putString("pending_code", code).putString("pending_proof", proof)
                    .putLong("pending_until", System.currentTimeMillis() + 300000L).apply()
                refresh()
                showDialog(AlertDialog.Builder(activity).setTitle("PowerNFT")
                    .setMessage(tr("Подтвердите запрос в боте. Сравните код запроса: ", "Approve in the bot. Compare request code: ") + code.takeLast(6) +
                        "\nTelegram ID: " + uid)
                    .setNegativeButton(tr("Отмена", "Cancel")) { _, _ -> clearPending() }
                    .setPositiveButton(tr("Открыть бота", "Open bot")) { _, _ ->
                        org.telegram.messenger.browser.Browser.openUrl(activity, "tg://resolve?domain=PowerNftauth_bot&start=pn_" + code)
                        pollBotAuth(false)
                    }.create())
            }
        }.start()
    }
    private fun pollBotAuth(manual: Boolean) {
        if (parentActivity == null || isFinished || isPaused || polling) return
        val store = securePrefs
        val code = store.getString("pending_code", null) ?: return
        val proof = store.getString("pending_proof", null) ?: return
        if (System.currentTimeMillis() >= store.getLong("pending_until", 0L)) {
            clearPending()
            message(tr("Запрос истёк. Подключитесь заново.", "Request expired. Connect again."))
            return
        }
        val account = currentAccount
        val uid = UserConfig.getInstance(account).getClientUserId()
        val generation = pollGeneration
        polling = true
        Thread {
            val result = try { PowerNftSync.request("POST", "/v1/bot-auth/poll", proof,
                org.json.JSONObject().put("code", code)) } catch (e: Exception) { null }
            org.telegram.messenger.AndroidUtilities.runOnUIThread {
                polling = false
                if (parentActivity == null || isFinished || currentAccount != account ||
                    UserConfig.getInstance(account).getClientUserId() != uid) return@runOnUIThread
                if (generation != pollGeneration || store.getString("pending_code", null) != code) {
                    pollBotAuth(false); return@runOnUIThread
                }
                when (result?.optString("status")) {
                    "approved" -> {
                        if (result.optLong("id") != uid) {
                            clearPending()
                            if (!isPaused) message(tr("Аккаунты не совпадают.", "Account mismatch."))
                        } else {
                            store.edit().putString("token", proof).apply()
                            clearPending()
                            if (!isPaused) message(tr("Аккаунт PowerNFT подключён.", "PowerNFT account connected."))
                        }
                    }
                    "expired", "denied" -> {
                        clearPending()
                        if (!isPaused) message(tr("Запрос истёк или отменён.", "Request expired or denied."))
                    }
                    else -> {
                        if (!isPaused) {
                            if (manual) message(if (result == null) tr("Сервер недоступен. Повторите попытку.", "Server unavailable. Retry.")
                                else tr("Ожидается подтверждение в боте.", "Waiting for bot approval."))
                            org.telegram.messenger.AndroidUtilities.runOnUIThread({
                                if (generation == pollGeneration) pollBotAuth(false)
                            }, 3000L)
                        }
                    }
                }
            }
        }.start()
    }
    override fun onResume() {
        super.onResume()
        pollBotAuth(false)
    }
    private fun syncRequest(method: String, path: String, token: String, body: org.json.JSONObject?, done: (org.json.JSONObject) -> Unit) {
        val account = currentAccount
        Thread {
            val result = try { PowerNftSync.request(method, path, token, body) } catch (e: Exception) { null }
            org.telegram.messenger.AndroidUtilities.runOnUIThread {
                if (parentActivity != null && !isFinished && currentAccount == account) {
                    if (result == null) message(tr("Ошибка PowerNFT API. Проверьте подключение и авторизацию.", "PowerNFT API error. Check connection and authorization."))
                    else done(result)
                }
            }
        }.start()
    }
    private fun publish(visible: Boolean) {
        val token = securePrefs.getString("token", null)
        if (token == null) { message(tr("Сначала подключитесь через бота.", "Connect via the bot first.")); return }
        val payload = if (visible) org.json.JSONObject().put("visible", true)
            .put("slugs", org.json.JSONArray(publicSlugs())).put("alias", prefs.getString("alias", "") ?: "")
            .put("designs", PowerNftDesigns.local(this)) else null
        syncRequest(if (visible) "PUT" else "DELETE", "/v1/me", token, payload) {
            message(if (visible) tr("Коллекция опубликована.", "Collection published.") else tr("Коллекция скрыта.", "Collection unpublished."))
        }
    }
    private fun publicSlugs(): List<String> = prefs.getStringSet("public_slugs", emptySet())?.sorted() ?: emptyList()
    private fun addPublicGift() {
        val activity = parentActivity ?: return
        val input = EditText(activity)
        input.setSingleLine(true)
        input.hint = "https://t.me/nft/PlushPepe-123"
        showDialog(AlertDialog.Builder(activity).setTitle(tr("Публичная ссылка NFT", "Public NFT link"))
            .setView(input).setNegativeButton(tr("Отмена", "Cancel"), null)
            .setPositiveButton(tr("Открыть", "Open")) { _, _ ->
                val slug = input.text.toString().trim().removePrefix("https://t.me/nft/").removePrefix("http://t.me/nft/")
                if (!slug.matches(Regex("[A-Za-z0-9]{2,64}-[0-9]{1,12}"))) {
                    message(tr("Нужна публичная ссылка t.me/nft/…", "Enter a public t.me/nft/… link."))
                } else openPublicGift(slug, true)
            }.create())
    }
    private var loadingGift = false
    private fun openPublicGift(slug: String, remember: Boolean) {
        if (loadingGift) return
        val account = currentAccount
        val request = org.telegram.tgnet.tl.TL_stars.getUniqueStarGift()
        request.slug = slug
        loadingGift = true
        org.telegram.tgnet.ConnectionsManager.getInstance(account).sendRequest(request) { response, _ ->
            org.telegram.messenger.AndroidUtilities.runOnUIThread {
                loadingGift = false
                val activity = parentActivity ?: return@runOnUIThread
                if (isFinished || isPaused || currentAccount != account) return@runOnUIThread
                val gift = (response as? org.telegram.tgnet.tl.TL_stars.TL_payments_uniqueStarGift)?.gift
                    as? org.telegram.tgnet.tl.TL_stars.TL_starGiftUnique
                val attributes = gift?.attributes
                if (gift == null || attributes == null ||
                    attributes.none { it is org.telegram.tgnet.tl.TL_stars.starGiftAttributeModel } ||
                    attributes.none { it is org.telegram.tgnet.tl.TL_stars.starGiftAttributeBackdrop } ||
                    attributes.none { it is org.telegram.tgnet.tl.TL_stars.starGiftAttributePattern }) {
                    message(tr("Подарок не найден или недоступен.", "Gift not found or unavailable."))
                    return@runOnUIThread
                }
                if (remember) {
                    val saved = publicSlugs().toMutableSet()
                    if (saved.size < 100) {
                        saved.add(slug)
                        prefs.edit().putStringSet("public_slugs", saved).apply()
                        refresh()
                    }
                }
                showDialog(org.telegram.ui.Stars.StarGiftPreviewSheet(activity, resourceProvider, account,
                    "PowerNFT • " + gift.title + " • " + tr("просмотр", "preview"), ArrayList(attributes), false))
            }
        }
    }
    private fun editValue(key: String, label: String, numeric: Boolean) {
        val activity = parentActivity ?: return
        val input = EditText(activity)
        input.setSingleLine(true)
        input.inputType = if (numeric) InputType.TYPE_CLASS_NUMBER else InputType.TYPE_CLASS_TEXT
        input.setText(if (numeric) prefs.getLong(key, 0).toString() else prefs.getString(key, "") ?: "")
        input.setSelection(input.text.length)
        showDialog(AlertDialog.Builder(activity).setTitle(label).setView(input)
            .setNegativeButton(tr("Отмена", "Cancel"), null)
            .setPositiveButton(tr("Сохранить", "Save")) { _, _ ->
                val value = input.text.toString().trim()
                if (numeric) {
                    val number = value.toLongOrNull()
                    if (number != null && number in 0L..999999999L) prefs.edit().putLong(key, number).apply()
                    else message(tr("Введите число от 0 до 999999999.", "Enter a number from 0 to 999999999."))
                } else prefs.edit().putString(key, value.take(40)).apply()
                refresh()
            }.create())
    }
    override fun onClick(item: UItem, view: View, position: Int, x: Float, y: Float) {
        when (item.id) {
            1 -> { prefs.edit().putBoolean("enabled", !prefs.getBoolean("enabled", true)).apply(); refresh() }
            2 -> {
                if (!prefs.getBoolean("enabled", true)) {
                    message(tr("Предпросмотр выключен.", "Preview disabled.")); return
                }
                val alias = prefs.getString("alias", "")?.ifBlank { "PowerNFT" } ?: "PowerNFT"
                val premium = if (prefs.getBoolean("premium", false)) " • Premium (demo)" else ""
                val collection = gifts.filter { it.name in owned }.joinToString("\n") { it.emoji + " " + it.name }
                message(tr("ЛОКАЛЬНЫЙ ПРЕДПРОСМОТР", "LOCAL PREVIEW") + "\n\n" + alias + premium +
                    "\n⭐ " + prefs.getLong("stars", 0) + " Stars (demo)" +
                    "\n💎 " + prefs.getLong("gram", 0) + " GRAM (demo)\n\n" +
                    collection.ifBlank { tr("Коллекция пуста", "Collection empty") })
            }
            8 -> addPublicGift()
            9 -> startBotAuth()
            10 -> pollBotAuth(true)
            13 -> clearPending()
            14 -> PowerNftDesigns.catalog(this) { refresh() }
            15 -> PowerNftDesigns.fromLink(this) { refresh() }
            16 -> PowerNftDesigns.collection(this, PowerNftDesigns.local(this), true) { refresh() }
            17 -> PowerNftDesigns.admin(this, securePrefs.getString("token", null))
            18 -> {
                if (securePrefs.getString("token", null).isNullOrBlank()) {
                    message(tr("Сначала подключитесь через бота.", "Connect via the bot first."))
                } else presentFragment(PowerNftStudioActivity(currentAccount))
            }
            11 -> {
                val activity = parentActivity ?: return
                showDialog(AlertDialog.Builder(activity).setTitle("PowerNFT")
                    .setMessage(tr("Опубликовать псевдоним и ссылки на NFT для других пользователей Powergram? Это не подтверждает владение NFT.", "Publish alias and NFT links for other Powergram users? This does not verify NFT ownership."))
                    .setNegativeButton(tr("Отмена", "Cancel"), null)
                    .setPositiveButton(tr("Опубликовать", "Publish")) { _, _ -> publish(true) }.create())
            }
            12 -> publish(false)
            in 200 until 200 + publicSlugs().size -> openPublicGift(publicSlugs()[item.id - 200], false)
            3 -> editValue("alias", tr("Псевдоним", "Display alias"), false)
            4 -> editValue("stars", tr("Тестовые звёзды", "Demo Stars"), true)
            5 -> editValue("gram", tr("Тестовые GRAM", "Demo GRAM"), true)
            6 -> { prefs.edit().putBoolean("premium", !prefs.getBoolean("premium", false)).apply(); refresh() }
            7 -> {
                val activity = parentActivity ?: return
                showDialog(AlertDialog.Builder(activity).setTitle("PowerNFT")
                    .setMessage(tr("Удалить настройки и коллекцию?", "Delete local settings and collection?"))
                    .setNegativeButton(tr("Отмена", "Cancel"), null)
                    .setPositiveButton(tr("Сбросить", "Reset")) { _, _ -> prefs.edit().clear().apply(); refresh() }.create())
            }
            in 100 until 100 + gifts.size -> {
                val name = gifts[item.id - 100].name
                val selected = owned.toMutableSet()
                if (!selected.add(name)) selected.remove(name)
                prefs.edit().putStringSet("gifts", selected).apply()
                refresh()
            }
        }
    }
}
''',encoding="utf-8")
sync_class=powernft_class.with_name("PowerNftSync.kt")
sync_class.write_text(r'''
package com.exteragram.messenger.preferences

import org.json.JSONObject
import org.telegram.ui.ActionBar.BaseFragment
import org.telegram.ui.ActionBar.AlertDialog
import org.telegram.messenger.AndroidUtilities
import java.net.URL
import java.net.HttpURLConnection
import java.util.Locale

object PowerNftSync {
    const val BASE = "https://powernft-api-production.up.railway.app"
    fun request(method: String, path: String, token: String?, body: JSONObject?): JSONObject {
        val conn = URL(BASE + path).openConnection() as HttpURLConnection
        try {
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 10000
            conn.readTimeout = 15000
            conn.requestMethod = method
            conn.setRequestProperty("Accept", "application/json")
            if (token != null) conn.setRequestProperty("Authorization", "Bearer " + token)
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val code = conn.responseCode
            if (code == 404 && method == "GET" && path.startsWith("/v1/profiles/")) return JSONObject().put("missing", true)
            if (code !in 200..299) error("HTTP " + code)
            return conn.inputStream.bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
        } finally { conn.disconnect() }
    }
    private val supporters = java.util.concurrent.ConcurrentHashMap<Long, Int>()
    private val collectibleCounts = java.util.concurrent.ConcurrentHashMap<Long, Int>()
    private val statuses = java.util.concurrent.ConcurrentHashMap<Long, String>()
    @JvmStatic fun statusName(uid: Long): String = statuses[uid] ?: ""
    @JvmStatic fun designCount(uid: Long): Int = collectibleCounts[uid] ?: 0
    @JvmStatic fun arrowCount(uid: Long): Int = supporters[uid] ?: 0
    @JvmStatic fun refreshSupport(fragment: BaseFragment, uid: Long, changed: Runnable) {
        if (uid <= 0) return
        Thread {
            val result = try { request("GET", "/v1/profiles/" + uid, null, null) } catch (e: Exception) { null }
            AndroidUtilities.runOnUIThread {
                if (fragment.parentActivity == null || fragment.isFinished || result == null) return@runOnUIThread
                val count = result.optInt("arrows", 0).coerceIn(0,100)
                val old = supporters.put(uid, count) ?: 0
                val n = result.optJSONArray("designs")?.length() ?: 0
                val oldN = collectibleCounts.put(uid,n) ?: 0
                val status = result.optJSONObject("studio_status")
                val label = if (status != null) status.optString("title") + " #" + status.optInt("number") else ""
                val oldStatus = statuses.put(uid, label) ?: ""
                if (old != count || oldN != n || oldStatus != label) changed.run()
            }
        }.start()
    }
    @JvmStatic fun showProfile(fragment: BaseFragment, uid: Long) {
        if (uid <= 0) return
        val ru = Locale.getDefault().language == "ru"
        Thread {
            val result = try { request("GET", "/v1/profiles/" + uid, null, null) } catch (e: Exception) { null }
            AndroidUtilities.runOnUIThread {
                val activity = fragment.parentActivity ?: return@runOnUIThread
                if (fragment.isFinished || fragment.isPaused) return@runOnUIThread
                val designs = result?.optJSONArray("designs")
                val slugs = result?.optJSONArray("slugs")
                val links = if (slugs == null) emptyArray<String>() else Array(slugs.length().coerceAtMost(100)) { slugs.optString(it) }
                val builder = AlertDialog.Builder(activity).setTitle("PowerNFT")
                when {
                    result == null -> builder.setMessage(if (ru) "Сервер недоступен." else "Server unavailable.")
                    result.optBoolean("missing") -> builder.setMessage(if (ru) "Публичная коллекция отсутствует." else "No public collection.")
                    else -> {
                        builder.setMessage((if (ru) "Локальная коллекция (не доказательство владения)" else "Local collection (not proof of ownership)") +
                            "\n" + result.optString("alias") + "\n" + links.joinToString("\n"))
                        val arrows = result.optInt("arrows", 0)
                        builder.setTitle("PowerNFT" + if (arrows > 0) " ◆ " + arrows else "")
                        if (designs != null && designs.length() > 0) builder.setPositiveButton(if (ru) "Открыть NFT (" + designs.length() + ")" else "View NFT (" + designs.length() + ")") { _, _ ->
                            PowerNftDesigns.collection(fragment, designs, false)
                        }
                        else if (links.isNotEmpty()) builder.setPositiveButton(if (ru) "Открыть первый NFT" else "Open first NFT") { _, _ ->
                            val slug = links[0]
                            if (slug.matches(Regex("[A-Za-z0-9]{2,64}-[0-9]{1,12}"))) org.telegram.messenger.browser.Browser.openUrl(activity, "https://t.me/nft/" + slug)
                        }
                    }
                }
                builder.setNegativeButton(if (ru) "Закрыть" else "Close", null)
                fragment.showDialog(builder.create())
            }
        }.start()
    }
}
''',encoding="utf-8")
shutil.copyfile("official/PowerNftDesigns.kt",powernft_class.with_name("PowerNftDesigns.kt"))
shutil.copyfile("official/PowerNftStudioActivity.kt",powernft_class.with_name("PowerNftStudioActivity.kt"))
preview_sheet=app/"src/main/java/org/telegram/ui/Stars/StarGiftPreviewSheet.java"
def powernft_card(s):
    return require_replace(s,"        private TLRPC.Document lastDocument;","""        public void setPowerNftPreview(TL_stars.starGiftAttributeModel model, TL_stars.starGiftAttributeBackdrop backdrop, TL_stars.starGiftAttributePattern pattern, String label) {
            cardBackground.setBackdrop(backdrop);
            cardBackground.setPattern(pattern);
            textView.setText(label);
            percentageView.setVisibility(View.GONE);
            imageView.setColorFilter(null);
            imageView.getImageReceiver().setAutoRepeat(1);
            setSticker(model.document, 80, new Attributes(backdrop, pattern, model), true);
            invalidate();
        }

        private TLRPC.Document lastDocument;""")
edit(preview_sheet,powernft_card)
(res/"drawable"/"powergram_support_arrow.xml").write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><path android:fillColor="#25D6CD" android:pathData="M12,1 L23,12 L12,23 L1,12 Z"/><path android:fillColor="#173D60" android:pathData="M12,5 L19,12 L16,15 L12,11 L8,15 L5,12 Z"/><path android:fillColor="#FFFFFF" android:pathData="M12,10 L17,15 L14.5,17.5 L12,15 L9.5,17.5 L7,15 Z"/></vector>',encoding="utf-8")
(res/"drawable"/"powernft_status_emblem.xml").write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="20dp" android:height="20dp" android:viewportWidth="24" android:viewportHeight="24"><path android:fillColor="#946EFF" android:pathData="M12,1 L23,12 L12,23 L1,12 Z"/><path android:fillColor="#F4F0FF" android:pathData="M12,5 L19,12 L12,19 L5,12 Z"/><path android:fillColor="#946EFF" android:pathData="M12,8 L16,12 L12,16 L8,12 Z"/></vector>',encoding="utf-8")
def powernft_preferences(s):
    s=require_replace(s,'        SOURCE_CODE;', '        SOURCE_CODE,\n        POWERNFT;')
    s=require_replace(s,'        items.add(uButton(PreferenceItem.OTHER_CATEGORY, getString(R.string.LocalOther), R.drawable.msg_fave, linkAlias = "other"))',
        '        items.add(uButton(PreferenceItem.POWERNFT, "PowerNFT", R.drawable.msg_plugins))\n        items.add(uButton(PreferenceItem.OTHER_CATEGORY, getString(R.string.LocalOther), R.drawable.msg_fave, linkAlias = "other"))')
    return require_replace(s,'            PreferenceItem.PLUGINS_CATEGORY -> presentFragment(PluginsActivity())',
        '            PreferenceItem.PLUGINS_CATEGORY -> presentFragment(PluginsActivity())\n            PreferenceItem.POWERNFT -> presentFragment(PowerNftActivity())')
edit(prefs,powernft_preferences)
# Add a distinct local collection row to the user's own main settings/profile.
profile=app/"src/main/java/org/telegram/ui/ProfileActivity.java"
def powernft_profile(s):
    s=require_replace(s,"    private int exteraRow;","    private int exteraRow;\n    private int powerNftRow;")
    s=require_replace(s,"        exteraRow = -1;","        exteraRow = -1;\n        powerNftRow = -1;")
    s=require_replace(s,"                exteraRow = rowCount++;","                exteraRow = rowCount++;\n                powerNftRow = rowCount++;")
    s=require_replace(s,"                presentFragment(new MainPreferencesActivity());","                presentFragment(new MainPreferencesActivity());\n            } else if (position == powerNftRow) {\n                if (myProfile || userId == getUserConfig().getClientUserId()) presentFragment(new com.exteragram.messenger.preferences.PowerNftActivity());\n                else com.exteragram.messenger.preferences.PowerNftSync.showProfile(ProfileActivity.this, userId);")
    s=require_replace(s,"                        textCell.setTextAndIcon(LocaleController.getString(R.string.Preferences), R.drawable.extera_outline, true);","                        textCell.setTextAndIcon(LocaleController.getString(R.string.Preferences), R.drawable.extera_outline, true);\n                    } else if (position == powerNftRow) {\n                        int arrows = com.exteragram.messenger.preferences.PowerNftSync.arrowCount(userId);\n                        int designs = com.exteragram.messenger.preferences.PowerNftSync.designCount(userId);\n                        String studioStatus = com.exteragram.messenger.preferences.PowerNftSync.statusName(userId);\n                        textCell.setTextAndIcon(\"PowerNFT · \" + designs + \" NFT\" + (arrows > 0 ? \" · ◆ \" + arrows : \"\") + (studioStatus.isEmpty() ? \"\" : \" · \" + studioStatus), arrows > 0 ? R.drawable.powergram_support_arrow : R.drawable.extera_outline, true);")
    s=require_replace(s,"                if (ExteraConfig.getShowIdAndDc() != 0) idDcRow = rowCount++;\n                if (userInfo != null) {","                if (ExteraConfig.getShowIdAndDc() != 0) idDcRow = rowCount++;\n                if (user != null && !isBot && currentEncryptedChat == null) powerNftRow = rowCount++;\n                if (userInfo != null) {")
    s=require_replace(s,"        super.onResume();\n        mainTabsHiddenByScroll = false;","        super.onResume();\n        if (userId > 0 && currentEncryptedChat == null) com.exteragram.messenger.preferences.PowerNftSync.refreshSupport(this, userId, () -> { if (listAdapter != null) listAdapter.notifyDataSetChanged(); updateProfileData(false); });\n        mainTabsHiddenByScroll = false;")
    s=require_replace(s,"                nameTextView.setRightDrawable(rightDrawable1);\n                nameTextView.setRightDrawable2(rightDrawable2);\n\n                rightIconIsStatus = hasStatus;","                if (com.exteragram.messenger.preferences.PowerNftSync.arrowCount(userId) > 0 && rightDrawable1 == null && rightDrawable2 == null && getContext() != null) {\n                    rightDrawable1 = androidx.core.content.ContextCompat.getDrawable(getContext(), R.drawable.powergram_support_arrow);\n                    nameTextViewRightDrawableContentDescription = \"Powergram supporter\";\n                }\n                if (!com.exteragram.messenger.preferences.PowerNftSync.statusName(userId).isEmpty() && rightDrawable1 == null && rightDrawable2 == null && getContext() != null) {\n                    rightDrawable1 = androidx.core.content.ContextCompat.getDrawable(getContext(), R.drawable.powernft_status_emblem);\n                    nameTextViewRightDrawableContentDescription = \"PowerNFT demo status\";\n                }\n                nameTextView.setRightDrawable(rightDrawable1);\n                nameTextView.setRightDrawable2(rightDrawable2);\n\n                rightIconIsStatus = hasStatus;")
    # Other profiles: add an explicit menu action, no automatic contact uploads.
    s=require_replace(s,"        if (userId != 0 && !isBot && !myProfile) {\n            otherItem.addSubItem(report,","        if (userId != 0 && !isBot && !myProfile) {\n            otherItem.addSubItem(98765, R.drawable.extera_outline, \"PowerNFT\");\n            otherItem.addSubItem(report,")
    s=s.replace("position == exteraRow ||","position == exteraRow || position == powerNftRow ||")
    # Handle the menu action in the original profile menu callback.
    s=require_replace(s,"                } else if (id == report) {","                } else if (id == 98765) {\n                    com.exteragram.messenger.preferences.PowerNftSync.showProfile(ProfileActivity.this, userId);\n                } else if (id == report) {")

    s=require_replace(s,"            put(++pointer, exteraRow, sparseIntArray);","            put(++pointer, exteraRow, sparseIntArray);\n            put(++pointer, powerNftRow, sparseIntArray);")
    return s
edit(profile,powernft_profile)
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
