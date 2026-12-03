package com.exteragram.messenger.preferences

import android.content.Context
import android.view.View
import android.widget.*
import android.text.InputType
import org.json.JSONArray
import org.json.JSONObject
import org.telegram.messenger.AndroidUtilities
import org.telegram.messenger.UserConfig
import org.telegram.tgnet.ConnectionsManager
import org.telegram.tgnet.tl.TL_stars
import org.telegram.ui.ActionBar.BaseFragment
import org.telegram.ui.ActionBar.AlertDialog
import org.telegram.ui.Stars.StarGiftPreviewSheet
import java.util.Locale

object PowerNftDesigns {
    private fun tr(r:String,e:String)=if(Locale.getDefault().language=="ru") r else e
    private fun prefs(f:BaseFragment)=requireNotNull(f.parentActivity).getSharedPreferences("powernft_"+UserConfig.getInstance(f.currentAccount).getClientUserId(),Context.MODE_PRIVATE)
    fun local(f:BaseFragment):JSONArray=try{JSONArray(prefs(f).getString("designs","[]") ?: "[]")}catch(e:Exception){JSONArray()}
    private fun save(f:BaseFragment,a:JSONArray){prefs(f).edit().putString("designs",a.toString()).apply()}
    private fun msg(f:BaseFragment,s:String){val c=f.parentActivity?:return;f.showDialog(AlertDialog.Builder(c).setTitle("PowerNFT").setMessage(s).setPositiveButton("OK",null).create())}
    private fun alive(f:BaseFragment,a:Int,u:Long)=f.parentActivity!=null && !f.isFinished && !f.isPaused && f.currentAccount==a && UserConfig.getInstance(a).getClientUserId()==u
    private fun box(c:Context)=LinearLayout(c).apply{orientation=LinearLayout.VERTICAL;setPadding(AndroidUtilities.dp(16f),AndroidUtilities.dp(8f),AndroidUtilities.dp(16f),AndroidUtilities.dp(8f))}
    private fun label(c:Context,s:String)=TextView(c).apply{text=s;textSize=14f;setTextColor(org.telegram.ui.ActionBar.Theme.getColor(org.telegram.ui.ActionBar.Theme.key_dialogTextBlack))}
    private fun scroll(c:Context,v:LinearLayout)=ScrollView(c).apply{addView(v)}
    fun catalog(f:BaseFragment,changed:()->Unit){
        val a=f.currentAccount;val u=UserConfig.getInstance(a).getClientUserId()
        val req=TL_stars.getStarGifts();req.hash=0
        ConnectionsManager.getInstance(a).sendRequest(req){response,err->AndroidUtilities.runOnUIThread{
            if(!alive(f,a,u))return@runOnUIThread
            val c=f.parentActivity?:return@runOnUIThread
            val gifts=(response as? TL_stars.TL_starGifts)?.gifts?.filter{it.can_upgrade||it.upgrade_stars>0}?:emptyList()
            if(gifts.isEmpty()){msg(f,tr("Каталог недоступен. Используйте ссылку NFT. ","Catalog unavailable. Use an NFT link. ")+(err?.text?:""));return@runOnUIThread}
            val names=gifts.map{g->g.title?.takeIf{it.isNotBlank()}?:((g.sticker?.attributes?.filterIsInstance<org.telegram.tgnet.TLRPC.TL_documentAttributeSticker>()?.firstOrNull()?.alt?:"🎁")+" • "+g.id)}
            f.showDialog(AlertDialog.Builder(c).setTitle(tr("Каталог Telegram","Telegram catalog")).setItems(names.map{it as CharSequence}.toTypedArray()){_,i->
                if(i in gifts.indices)load(f,gifts[i].id,names[i]){attrs->editor(f,gifts[i].id,names[i],attrs,changed)}
            }.setNegativeButton(tr("Закрыть","Close"),null).create())
        }}
    }
    fun fromLink(f:BaseFragment,changed:()->Unit){
        val c=f.parentActivity?:return
        val input=EditText(c).apply{setSingleLine(true);hint="https://t.me/nft/PlushPepe-123"}
        f.showDialog(AlertDialog.Builder(c).setTitle(tr("Ссылка NFT","NFT link")).setView(input).setNegativeButton(tr("Отмена","Cancel"),null).setPositiveButton(tr("Загрузить","Load")){_,_->
            val slug=input.text.toString().trim().removePrefix("https://t.me/nft/").removePrefix("http://t.me/nft/")
            if(!slug.matches(Regex("[A-Za-z0-9]{2,64}-[0-9]{1,12}"))){msg(f,tr("Неверная ссылка.","Invalid link."));return@setPositiveButton}
            val a=f.currentAccount;val u=UserConfig.getInstance(a).getClientUserId()
            val req=TL_stars.getUniqueStarGift();req.slug=slug
            ConnectionsManager.getInstance(a).sendRequest(req){response,err->AndroidUtilities.runOnUIThread{
                if(!alive(f,a,u))return@runOnUIThread
                val g=(response as? TL_stars.TL_payments_uniqueStarGift)?.gift as? TL_stars.TL_starGiftUnique
                if(g==null||g.gift_id<=0)msg(f,tr("NFT не найден: ","NFT not found: ")+(err?.text?:""))
                else load(f,g.gift_id,g.title?:slug,g.attributes){attrs->editor(f,g.gift_id,g.title?:slug,attrs,changed)}
            }}
        }.create())
    }
    private fun load(f:BaseFragment,id:Long,title:String,fallback:List<TL_stars.StarGiftAttribute> = emptyList(),ready:(List<TL_stars.StarGiftAttribute>)->Unit){
        val a=f.currentAccount;val u=UserConfig.getInstance(a).getClientUserId()
        val req=TL_stars.getStarGiftUpgradePreview();req.gift_id=id
        ConnectionsManager.getInstance(a).sendRequest(req){response,err->AndroidUtilities.runOnUIThread{
            if(!alive(f,a,u))return@runOnUIThread
            val attrs=(response as? TL_stars.starGiftUpgradePreview)?.sample_attributes.orEmpty()+fallback
            if(attrs.none{it is TL_stars.starGiftAttributeModel}||attrs.none{it is TL_stars.starGiftAttributeBackdrop}||attrs.none{it is TL_stars.starGiftAttributePattern})
                msg(f,tr("Атрибуты недоступны: ","Attributes unavailable: ")+title+" "+(err?.text?:""))
            else ready(attrs)
        }}
    }
    private fun editor(f:BaseFragment,id:Long,title:String,attrs:List<TL_stars.StarGiftAttribute>,changed:()->Unit){
        val c=f.parentActivity?:return
        val models=attrs.filterIsInstance<TL_stars.starGiftAttributeModel>().distinctBy{it.name}
        val backs=attrs.filterIsInstance<TL_stars.starGiftAttributeBackdrop>().distinctBy{it.name}
        val patterns=attrs.filterIsInstance<TL_stars.starGiftAttributePattern>().distinctBy{it.name}
        val v=box(c);v.addView(label(c,tr("Демонстрационный дизайн · не владение NFT","Preview design · not NFT ownership")))
        val card=StarGiftPreviewSheet.GiftAttributeCell(c,f.currentAccount,f.resourceProvider)
        v.addView(card,LinearLayout.LayoutParams(-1,AndroidUtilities.dp(150f)))
        fun select(names:List<String>,heading:String):Spinner{
            v.addView(label(c,heading))
            val spinner=Spinner(c);spinner.adapter=ArrayAdapter(c,android.R.layout.simple_spinner_dropdown_item,names);v.addView(spinner);return spinner
        }
        val m=select(models.map{it.name},tr("Модель","Model"))
        val b=select(backs.map{it.name},tr("Фон","Backdrop"))
        val p=select(patterns.map{it.name},tr("Узор","Pattern"))
        v.addView(label(c,tr("Демонстрационный номер","Preview number")))
        val n=EditText(c).apply{inputType=InputType.TYPE_CLASS_NUMBER;setSingleLine(true);setText("1")};v.addView(n)
        fun paint(){if(m.selectedItemPosition>=0&&b.selectedItemPosition>=0&&p.selectedItemPosition>=0)
            card.setPowerNftPreview(models[m.selectedItemPosition],backs[b.selectedItemPosition],patterns[p.selectedItemPosition],title+" • PowerNFT")}
        val listener=object:AdapterView.OnItemSelectedListener{
            override fun onItemSelected(parent:AdapterView<*>?,view:View?,position:Int,id:Long){paint()}
            override fun onNothingSelected(parent:AdapterView<*>?){}
        }
        m.onItemSelectedListener=listener;b.onItemSelectedListener=listener;p.onItemSelectedListener=listener;paint()
        f.showDialog(AlertDialog.Builder(c).setTitle(title).setView(scroll(c,v)).setNegativeButton(tr("Отмена","Cancel"),null).setPositiveButton(tr("Добавить","Add")){_,_->
            val number=n.text.toString().toIntOrNull()
            if(number==null||number !in 1..999999999){msg(f,tr("Неверный номер.","Invalid number."));return@setPositiveButton}
            val all=local(f)
            if(all.length()>=30||m.selectedItemPosition<0||b.selectedItemPosition<0||p.selectedItemPosition<0){msg(f,tr("Лимит: 30 дизайнов.","Limit: 30 designs."));return@setPositiveButton}
            all.put(JSONObject().put("gift_id",id).put("title",title.take(100)).put("model",models[m.selectedItemPosition].name).put("backdrop",backs[b.selectedItemPosition].name).put("pattern",patterns[p.selectedItemPosition].name).put("number",number))
            save(f,all);changed();msg(f,tr("Дизайн сохранён. Опубликуйте коллекцию для других пользователей.","Saved. Publish your collection to share."))
        }.create())
    }
    fun collection(f:BaseFragment,all:JSONArray,own:Boolean,changed:()->Unit={}){
        val c=f.parentActivity?:return
        if(all.length()==0){msg(f,tr("Коллекция пуста.","Collection empty."));return}
        val names=Array<CharSequence>(all.length().coerceAtMost(30)){i->val g=all.optJSONObject(i);(g?.optString("title")?:"PowerNFT")+" • #"+(g?.optInt("number")?:0)+" • "+(g?.optString("model")?:"")}
        f.showDialog(AlertDialog.Builder(c).setTitle(tr("PowerNFT · демонстрационные дизайны","PowerNFT · preview designs")).setItems(names){_,i->
            val g=all.optJSONObject(i)?:return@setItems
            load(f,g.optLong("gift_id"),g.optString("title")){attrs->
                val m=attrs.filterIsInstance<TL_stars.starGiftAttributeModel>().firstOrNull{it.name==g.optString("model")}
                val b=attrs.filterIsInstance<TL_stars.starGiftAttributeBackdrop>().firstOrNull{it.name==g.optString("backdrop")}
                val p=attrs.filterIsInstance<TL_stars.starGiftAttributePattern>().firstOrNull{it.name==g.optString("pattern")}
                if(m==null||b==null||p==null){msg(f,tr("Атрибуты недоступны.","Attributes unavailable."));return@load}
                val v=box(c);val card=StarGiftPreviewSheet.GiftAttributeCell(c,f.currentAccount,f.resourceProvider)
                card.setPowerNftPreview(m,b,p,g.optString("title")+" • #"+g.optInt("number"))
                v.addView(card,LinearLayout.LayoutParams(-1,AndroidUtilities.dp(150f)));v.addView(label(c,tr("Демонстрационный номер · не владение NFT","Preview number · not NFT ownership")+"\n"+m.name+" · "+b.name+" · "+p.name))
                val d=AlertDialog.Builder(c).setTitle("PowerNFT").setView(v).setNegativeButton(tr("Закрыть","Close"),null)
                if(own)d.setNeutralButton(tr("Удалить","Delete")){_,_->val current=local(f);if(current.optJSONObject(i)?.toString()==g.toString()){current.remove(i);save(f,current);changed()}}
                f.showDialog(d.create())
            }
        }.setNegativeButton(tr("Закрыть","Close"),null).create())
    }
    fun admin(f:BaseFragment,token:String?){
        if(token.isNullOrBlank()){msg(f,tr("Сначала подключитесь через бота.","Connect via bot first."));return}
        val a=f.currentAccount;val u=UserConfig.getInstance(a).getClientUserId()
        Thread{
            val r=try{PowerNftSync.request("GET","/v1/me",token,null)}catch(e:Exception){null}
            AndroidUtilities.runOnUIThread{
                if(!alive(f,a,u))return@runOnUIThread
                if(r==null||r.optLong("id")!=u||!r.optBoolean("admin")){msg(f,tr("Нет доступа к админ-панели. Ваш ID: ","Admin access required. Your ID: ")+u);return@runOnUIThread}
                val c=f.parentActivity?:return@runOnUIThread;val v=box(c)
                val target=EditText(c).apply{inputType=InputType.TYPE_CLASS_NUMBER;hint="Telegram ID"}
                val count=EditText(c).apply{inputType=InputType.TYPE_CLASS_NUMBER;hint="0–100"}
                v.addView(label(c,tr("Выдать или снять стрелки поддержки","Set or remove supporter arrows")));v.addView(target);v.addView(count)
                f.showDialog(AlertDialog.Builder(c).setTitle(tr("Админ-панель Powergram","Powergram admin")).setView(v).setNegativeButton(tr("Закрыть","Close"),null).setPositiveButton(tr("Сохранить","Save")){_,_->
                    val id=target.text.toString().toLongOrNull();val n=count.text.toString().toIntOrNull()
                    if(id==null||id<=0||n==null||n !in 0..100){msg(f,tr("Неверные данные.","Invalid input."));return@setPositiveButton}
                    Thread{
                        val result=try{PowerNftSync.request("PUT","/v1/admin/support",token,JSONObject().put("id",id).put("arrows",n))}catch(e:Exception){null}
                        AndroidUtilities.runOnUIThread{if(alive(f,a,u))msg(f,if(result?.optInt("arrows",-1)==n)tr("Стрелки обновлены.","Arrows updated.")else tr("Ошибка сервера.","Server error."))}
                    }.start()
                }.create())
            }
        }.start()
    }
}
