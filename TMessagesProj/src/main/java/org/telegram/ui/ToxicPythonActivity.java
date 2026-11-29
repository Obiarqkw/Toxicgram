package org.telegram.ui;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.GradientDrawable;
import android.view.View;
import android.widget.*;
import org.json.*;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.R;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.*;
import org.telegram.ui.Cells.TextSettingsCell;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;

public final class ToxicPythonActivity extends BaseFragment {
    private static final int PICK=8313;
    private LinearLayout root,rows;
    private ToxicPythonRunner running;
    private int dp(float v){return AndroidUtilities.dp(v);}
    private TextView text(Context c,String value,int size){
        TextView t=new TextView(c);t.setText(value);t.setTextSize(size);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));t.setPadding(dp(16),dp(10),dp(16),dp(10));return t;
    }
    private void row(LinearLayout list,String title,Runnable action){
        TextSettingsCell cell=new TextSettingsCell(list.getContext());cell.setText(title,true);cell.setOnClickListener(v->action.run());list.addView(cell,new LinearLayout.LayoutParams(-1,-2));
    }
    private LinearLayout card(Context c){
        LinearLayout v=new LinearLayout(c);v.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable d=new GradientDrawable();d.setColor(Theme.getColor(Theme.key_windowBackgroundWhite));d.setCornerRadius(dp(18));v.setBackground(d);v.setClipToOutline(true);return v;
    }
    private void add(LinearLayout child){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.bottomMargin=dp(12);root.addView(child,p);}
    @Override public View createView(Context c){
        actionBar.setTitle("Python-плагины");actionBar.setCastShadows(false);actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){@Override public void onItemClick(int id){if(id==-1)finishFragment();}});
        ScrollView scroll=new ScrollView(c);root=new LinearLayout(c);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(12),dp(12),dp(12),dp(24));scroll.addView(root);scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));
        LinearLayout intro=card(c);intro.addView(text(c,"Toxic Python · CPython 3.11\nSDK 1.0 · экспериментальная версия",17));
        intro.addView(text(c,"Выполняйте только доверенный Python-код. Отдельный процесс не является песочницей: плагин имеет права приложения. Автозапуск и автоматические обновления отключены.",14));add(intro);
        LinearLayout menu=card(c);row(menu,"Установить .py или .plugin",this::pick);
        row(menu,"Каталог Toxicgram",this::catalog);row(menu,"Остановить выполнение",()->{if(running!=null)running.cancel();});add(menu);
        rows=card(c);add(rows);fragmentView=scroll;render();return scroll;
    }
    private JSONArray list(){try{return new JSONArray(ToxicgramRpc.pythonPlugins(currentAccount));}catch(Exception e){return new JSONArray();}}
    private void render(){
        if(rows==null)return;rows.removeAllViews();JSONArray a=list();rows.addView(text(rows.getContext(),"Установленные · "+a.length(),16));
        for(int i=0;i<a.length();i++){JSONObject p=a.optJSONObject(i);if(p!=null)row(rows,p.optString("name")+" · "+p.optString("version"),()->details(p));}
        if(a.length()==0)rows.addView(text(rows.getContext(),"Пока нет Python-плагинов",14));
    }
    private void alert(String title,String message){
        if(getParentActivity()!=null)new AlertDialog.Builder(getParentActivity()).setTitle(title).setMessage(message).setPositiveButton("OK",null).show();
    }
    private void details(JSONObject p){
        if(getParentActivity()==null)return;
        new AlertDialog.Builder(getParentActivity()).setTitle(p.optString("name")).setMessage("Версия: "+p.optString("version")+"\nSHA-256: "+p.optString("sha256")+"\n\nЗапуск только вручную.").setPositiveButton("Запустить",(d,w)->confirmRun(p)).setNeutralButton("Исходник",(d,w)->alert("Python-код",p.optString("source"))).setNegativeButton("Удалить",(d,w)->{
            new AlertDialog.Builder(getParentActivity()).setTitle("Удалить плагин?").setNegativeButton("Отмена",null).setPositiveButton("Удалить",(dlg,x)->{JSONArray a=list(),b=new JSONArray();for(int i=0;i<a.length();i++){JSONObject q=a.optJSONObject(i);if(q!=null&&!p.optString("id").equals(q.optString("id")))b.put(q);}ToxicgramRpc.setPythonPlugins(currentAccount,b.toString());render();}).show();
        }).show();
    }
    private void confirmRun(JSONObject p){
        if(!ToxicgramRpc.pluginEngineEnabled(currentAccount)){alert("Python","Система плагинов выключена.");return;}
        if(running!=null){alert("Python","Уже выполняется плагин.");return;}
        new AlertDialog.Builder(getParentActivity()).setTitle("Запустить Python-код?").setMessage("Запуск даст коду права приложения. Он может обращаться к данным и сети. Запускайте только проверенный вами код.").setNegativeButton("Отмена",null).setPositiveButton("Запустить",(d,w)->{
            if(running!=null||!ToxicgramRpc.pluginEngineEnabled(currentAccount)||getParentActivity()==null)return;
            running=new ToxicPythonRunner(getParentActivity());running.run(p.optString("source"),(result,error)->{
                running=null;
                if(error!=null){alert("Python",error);return;}
                try{JSONObject r=new JSONObject(result);alert(r.optBoolean("ok")?"Результат":"Ошибка Python",r.optString("error")+"\n"+r.optString("output")+"\n"+r.optString("result"));}catch(Exception e){alert("Python","Некорректный ответ движка.");}
            });
        }).show();
    }
    private String sha(String source)throws Exception{
        byte[] bytes=MessageDigest.getInstance("SHA-256").digest(source.getBytes(StandardCharsets.UTF_8));StringBuilder s=new StringBuilder();for(byte b:bytes)s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));return s.toString();
    }
    private void install(String name,String version,String source,String expected){
        try{
            if(source.trim().isEmpty()||source.getBytes(StandardCharsets.UTF_8).length>65536)throw new IOException("Размер кода превышает лимит или файл пуст");
            if(name.isEmpty()||name.length()>80||version.length()>24)throw new IOException("Некорректные метаданные");
            String hash=sha(source);if(expected!=null&&!hash.equals(expected))throw new IOException("Контрольная сумма не совпадает");
            JSONArray a=list();for(int i=0;i<a.length();i++)if(hash.equals(a.getJSONObject(i).optString("sha256")))throw new IOException("Этот код уже установлен");
            if(a.length()>=20)throw new IOException("Лимит 20 плагинов");
            JSONObject p=new JSONObject().put("id",UUID.randomUUID().toString()).put("name",name).put("version",version).put("sha256",hash).put("source",source);
            new AlertDialog.Builder(getParentActivity()).setTitle("Установить "+name+"?").setMessage("Код не будет запущен автоматически. Проверьте исходник перед запуском.\n\n"+source).setNegativeButton("Отмена",null).setPositiveButton("Установить",(d,w)->{
                JSONArray next=list();if(next.length()>=20){alert("Python","Лимит плагинов");return;}next.put(p);ToxicgramRpc.setPythonPlugins(currentAccount,next.toString());render();
            }).show();
        }catch(Exception e){alert("Ошибка установки",e.getMessage());}
    }
    private void pick(){
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("*/*");
        try{startActivityForResult(i,PICK);}catch(Exception e){alert("Python","Выбор файла недоступен.");}
    }
    @Override public void onActivityResultFragment(int request,int result,Intent data){
        super.onActivityResultFragment(request,result,data);if(request!=PICK||result!=Activity.RESULT_OK||data==null||data.getData()==null||getParentActivity()==null)return;
        android.net.Uri uri=data.getData();
        try(InputStream in=getParentActivity().getContentResolver().openInputStream(uri);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            if(in==null)throw new IOException("Файл недоступен");
            byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>65536)throw new IOException("Файл больше 64 КБ");out.write(b,0,n);}
            String name="Локальный Python-плагин";
            try(android.database.Cursor cur=getParentActivity().getContentResolver().query(uri,new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){
                if(cur!=null&&cur.moveToFirst()){String v=cur.getString(0);if(v!=null&&!v.isEmpty())name=v.substring(0,Math.min(80,v.length()));}
            }catch(Exception ignored){}
            install(name,"local",new String(out.toByteArray(),StandardCharsets.UTF_8),null);
        }catch(Exception e){alert("Ошибка импорта",e.getMessage());}
    }
    private void catalog(){
        ToxicgramRpc.pythonCatalog(currentAccount,(data,error)->{
            if(getParentActivity()==null)return;
            if(error!=null){alert("Каталог",error);return;}
            JSONArray a=data.optJSONArray("plugins");
            if(a==null||a.length()==0){alert("Каталог","Нет плагинов");return;}
            String[] names=new String[a.length()];for(int i=0;i<names.length;i++){JSONObject p=a.optJSONObject(i);names[i]=p==null?"Плагин":p.optString("name")+" · "+p.optString("version");}
            new AlertDialog.Builder(getParentActivity()).setTitle("Каталог Toxicgram").setItems(names,(d,w)->{JSONObject p=a.optJSONObject(w);if(p!=null)install(p.optString("name"),p.optString("version"),p.optString("source"),p.optString("sha256"));}).show();
        });
    }
    @Override public void onFragmentDestroy(){if(running!=null)running.cancel();super.onFragmentDestroy();}
}
