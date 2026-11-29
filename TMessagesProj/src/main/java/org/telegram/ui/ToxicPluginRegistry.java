package org.telegram.ui;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.tgnet.ToxicgramRpc;
import java.util.Arrays;
import java.util.Locale;

/** Toxicgram declarative plugin API v1. No arbitrary code execution or network access. */
public final class ToxicPluginRegistry {
    public static final String[] OPTIONS={"ghost","hide_chats","deleted"};
    public static final String[] EFFECTS={"none","aurora","gold","neon","ice"};
    private ToxicPluginRegistry(){}
    public static JSONArray list(int account){
        try{return new JSONArray(ToxicgramRpc.extraPlugins(account));}catch(Exception e){return new JSONArray();}
    }
    public static boolean supports(String action){return Arrays.asList(OPTIONS).contains(action)||Arrays.asList(EFFECTS).contains(action);}
    public static String capability(String action){
        if("ghost".equals(action))return "Скрывать статус онлайн и прочтение личных сообщений";
        if("hide_chats".equals(action))return "Скрывать основной список чатов";
        if("deleted".equals(action))return "Хранить локальные копии полученных текстов";
        return "Менять оформление собственного профиля";
    }
    public static JSONObject normalize(JSONObject raw)throws Exception{
        int api=raw.optInt("api",1);if(api!=1)throw new IllegalArgumentException("Неподдерживаемая версия API");
        String name=raw.getString("name").trim(),action=raw.getString("action");
        if(name.isEmpty()||name.length()>48||!supports(action))throw new IllegalArgumentException("Недопустимое имя или действие");
        String id=raw.optString("id","").trim();
        if(id.isEmpty())id="legacy."+Integer.toHexString((name+"\n"+action).hashCode());
        if(!id.matches("[A-Za-z0-9_.-]{1,80}"))throw new IllegalArgumentException("Некорректный ID");
        String version=raw.optString("version","1.0").trim(),author=raw.optString("author","Не указан").trim(),description=raw.optString("description","").trim();
        if(version.length()>24||author.length()>64||description.length()>600)throw new IllegalArgumentException("Слишком длинные метаданные");
        return new JSONObject().put("api",1).put("id",id).put("name",name).put("action",action).put("version",version).put("author",author).put("description",description).put("enabled",false);
    }
    public static String id(JSONObject raw){
        try{return normalize(raw).getString("id");}catch(Exception e){return "";}
    }
    public static boolean installed(int account,String id){
        JSONArray a=list(account);for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&id.equals(id(p)))return true;}return false;
    }
    public static void install(int account,JSONObject raw)throws Exception{
        JSONObject clean=normalize(raw);JSONArray a=list(account);
        if(installed(account,clean.getString("id")))throw new IllegalArgumentException("Плагин уже установлен");
        if(a.length()>=40)throw new IllegalArgumentException("Достигнут лимит установленных плагинов");
        a.put(clean);ToxicgramRpc.setExtraPlugins(account,a.toString());
    }
    public static void remove(int account,String id){
        JSONArray a=list(account),next=new JSONArray();
        for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&!id.equals(id(p)))next.put(p);}
        ToxicgramRpc.setExtraPlugins(account,next.toString());cleanup(account);
    }
    public static void enable(int account,String id,boolean enabled)throws Exception{
        JSONArray a=list(account);for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&id.equals(id(p))){
            if(!Arrays.asList(OPTIONS).contains(p.optString("action")))throw new IllegalArgumentException("Этот плагин запускается вручную");
            JSONObject clean=normalize(p);clean.put("enabled",enabled);a.put(i,clean);
            ToxicgramRpc.setExtraPlugins(account,a.toString());cleanup(account);return;
        }}
        throw new IllegalArgumentException("Плагин не найден");
    }
    public static void disableForOption(int account,String option){
        JSONArray a=list(account);boolean changed=false;
        for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&option.equals(p.optString("action"))&&p.optBoolean("enabled"))try{p.put("enabled",false);changed=true;}catch(Exception ignored){}}
        if(changed)ToxicgramRpc.setExtraPlugins(account,a.toString());
    }
    public static boolean provides(int account,String option){
        if(!ToxicgramRpc.pluginEngineEnabled(account)||!Arrays.asList(OPTIONS).contains(option))return false;
        JSONArray a=list(account);
        for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null&&p.optBoolean("enabled",false)&&option.equals(p.optString("action"))&&p.optInt("api",1)==1)return true;}
        return false;
    }
    public static void cleanup(int account){if(!ToxicgramRpc.option(account,"deleted"))ToxicgramRpc.clearDeleted(account);}
    public static JSONArray catalog(){
        JSONArray a=new JSONArray();
        String[][] values={{"toxic.ghost","Ghost Mode","ghost","Режим призрака для личных чатов."},{"toxic.hide","Quick Hide","hide_chats","Быстро скрывает основной список чатов."},{"toxic.archive","Deleted Archive","deleted","Локальный архив ранее полученных текстов."},{"toxic.aurora","Aurora Profile","aurora","Анимированная рамка северного сияния."},{"toxic.gold","Gold Profile","gold","Золотая анимированная рамка."}};
        for(String[] v:values)try{a.put(new JSONObject().put("id",v[0]).put("name",v[1]).put("action",v[2]).put("description",v[3]).put("author","Toxicgram").put("version","1.0").put("api",1));}catch(Exception ignored){}
        return a;
    }
}
