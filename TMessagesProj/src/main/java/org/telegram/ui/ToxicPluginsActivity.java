package org.telegram.ui;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.GradientDrawable;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import org.json.*;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.R;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.*;
import org.telegram.ui.Cells.TextCheckCell;
import org.telegram.ui.Cells.TextSettingsCell;
import org.telegram.ui.Components.EditTextBoldCursor;
import org.telegram.ui.Stories.recorder.ButtonWithCounterView;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;

/** Native plugin manager inspired by the exteraGram settings flow, using Toxicgram API v1. */
public class ToxicPluginsActivity extends BaseFragment {
    private static final int IMPORT=8312;
    private LinearLayout root,rows;
    private TextView installedTab,catalogTab;
    private TextCheckCell engine;
    private boolean catalog;
    private String query="";
    private int dp(float v){return AndroidUtilities.dp(v);}
    private int color(int k){return Theme.getColor(k);}
    private GradientDrawable bg(int c,int r){GradientDrawable d=new GradientDrawable();d.setColor(c);d.setCornerRadius(dp(r));return d;}
    private LinearLayout column(Context c){LinearLayout l=new LinearLayout(c);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private TextView label(Context c,String text,int size,int color,boolean bold){TextView t=new TextView(c);t.setText(text);t.setTextSize(size);t.setTextColor(color);if(bold)t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);return t;}
    private void add(LinearLayout l,View v,int top){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.topMargin=dp(top);l.addView(v,p);}
    private void alert(String message){if(getParentActivity()!=null)new AlertDialog.Builder(getParentActivity()).setTitle("Плагины").setMessage(message).setPositiveButton("OK",null).show();}
    @Override public View createView(Context c){
        actionBar.setTitle("Плагины");actionBar.setCastShadows(false);actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.createMenu().addItem(71,"＋");
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){@Override public void onItemClick(int id){if(id==-1)finishFragment();else if(id==71)pickFile();}});
        ScrollView scroll=new ScrollView(c);scroll.setFillViewport(true);scroll.setBackgroundColor(color(Theme.key_windowBackgroundGray));
        root=column(c);root.setPadding(dp(12),dp(8),dp(12),dp(24));scroll.addView(root);fragmentView=scroll;
        engine=new TextCheckCell(c);engine.setTextAndCheck("Система плагинов",ToxicgramRpc.pluginEngineEnabled(currentAccount),false);engine.setBackground(bg(color(Theme.key_windowBackgroundWhite),18));
        engine.setOnClickListener(v->{boolean on=!ToxicgramRpc.pluginEngineEnabled(currentAccount);ToxicgramRpc.setPluginEngineEnabled(currentAccount,on);engine.setChecked(on);render();});add(root,engine,0);
        TextView desc=label(c,"Toxicgram Plugin API 1 · локальные расширения",13,color(Theme.key_windowBackgroundWhiteGrayText2),false);desc.setPadding(dp(12),dp(4),dp(12),0);add(root,desc,4);
        EditTextBoldCursor search=new EditTextBoldCursor(c);search.setTextSize(16);search.setSingleLine(true);search.setHint("Поиск плагинов");search.setTextColor(color(Theme.key_windowBackgroundWhiteBlackText));search.setHintTextColor(color(Theme.key_windowBackgroundWhiteGrayText2));search.setPadding(dp(16),dp(12),dp(16),dp(12));search.setBackground(bg(color(Theme.key_windowBackgroundWhite),18));
        search.addTextChangedListener(new TextWatcher(){public void beforeTextChanged(CharSequence s,int st,int count,int after){}public void onTextChanged(CharSequence s,int st,int before,int count){query=s.toString().toLowerCase(Locale.ROOT);render();}public void afterTextChanged(Editable e){}});
        add(root,search,16);
        LinearLayout tabs=new LinearLayout(c);tabs.setPadding(dp(4),dp(4),dp(4),dp(4));tabs.setBackground(bg(color(Theme.key_windowBackgroundWhite),20));
        installedTab=label(c,"Установленные",14,0,true);catalogTab=label(c,"Каталог",14,0,true);
        for(TextView t:new TextView[]{installedTab,catalogTab}){t.setGravity(Gravity.CENTER);tabs.addView(t,new LinearLayout.LayoutParams(0,dp(38),1));}
        installedTab.setOnClickListener(v->{catalog=false;render();});catalogTab.setOnClickListener(v->{catalog=true;render();});add(root,tabs,12);
        rows=column(c);add(root,rows,10);
        ButtonWithCounterView install=new ButtonWithCounterView(c,getResourceProvider()).setRound();install.setText("Установить из файла",false);install.setOnClickListener(v->pickFile());LinearLayout.LayoutParams bp=new LinearLayout.LayoutParams(-1,dp(48));bp.topMargin=dp(16);root.addView(install,bp);
        TextView info=label(c,"Файлы .plugin и .json в формате Toxicgram API. Для Python откройте отдельный раздел ниже. SDK exteraGram пока не поддерживается.",13,color(Theme.key_windowBackgroundWhiteGrayText2),false);info.setPadding(dp(12),dp(4),dp(12),0);add(root,info,8);
        TextSettingsCell python=new TextSettingsCell(c);
        python.setText("Python-плагины · экспериментально",false);python.setBackground(bg(color(Theme.key_windowBackgroundWhite),18));python.setOnClickListener(v->presentFragment(new ToxicPythonActivity()));add(root,python,12);
        render();return fragmentView;
    }
    @Override public void onResume(){super.onResume();if(engine!=null){engine.setChecked(ToxicgramRpc.pluginEngineEnabled(currentAccount));render();}}
    private void render(){
        if(rows==null)return;
        rows.removeAllViews();int blue=color(Theme.key_windowBackgroundWhiteBlueText),muted=color(Theme.key_windowBackgroundWhiteGrayText2);
        installedTab.setTextColor(catalog?muted:blue);catalogTab.setTextColor(catalog?blue:muted);
        installedTab.setBackground(catalog?null:bg(color(Theme.key_listSelector),16));catalogTab.setBackground(catalog?bg(color(Theme.key_listSelector),16):null);
        JSONArray items=catalog?ToxicPluginRegistry.catalog():ToxicPluginRegistry.list(currentAccount);int shown=0;
        for(int i=0;i<items.length();i++){
            JSONObject item=items.optJSONObject(i);if(item==null)continue;
            JSONObject p;try{p=ToxicPluginRegistry.normalize(item);}catch(Exception e){continue;}
            if(!query.isEmpty()&&!p.toString().toLowerCase(Locale.ROOT).contains(query))continue;
            shown++;boolean enabled=item.optBoolean("enabled",false);
            add(rows,pluginRow(p,enabled),8);
        }
        if(shown==0){TextView empty=label(rows.getContext(),query.isEmpty()?"Пока нет установленных плагинов.\nОткройте каталог или установите файл.":"Ничего не найдено",16,muted,false);empty.setGravity(Gravity.CENTER);empty.setPadding(dp(16),dp(30),dp(16),dp(30));empty.setBackground(bg(color(Theme.key_windowBackgroundWhite),20));add(rows,empty,0);}
    }
    private View pluginRow(JSONObject p,boolean enabled){
        Context c=rows.getContext();LinearLayout wrap=column(c);wrap.setPadding(dp(14),dp(12),dp(14),dp(10));wrap.setBackground(bg(color(Theme.key_windowBackgroundWhite),20));
        LinearLayout top=new LinearLayout(c);top.setGravity(Gravity.CENTER_VERTICAL);
        TextView icon=label(c,"✦",25,0xffffffff,true);icon.setGravity(Gravity.CENTER);icon.setBackground(bg(0xff8566e9,14));top.addView(icon,new LinearLayout.LayoutParams(dp(44),dp(44)));
        LinearLayout details=column(c);LinearLayout.LayoutParams d=new LinearLayout.LayoutParams(0,-2,1);d.leftMargin=dp(12);top.addView(details,d);
        add(details,label(c,p.optString("name"),17,color(Theme.key_windowBackgroundWhiteBlackText),true),0);
        add(details,label(c,p.optString("author")+" · v"+p.optString("version"),13,color(Theme.key_windowBackgroundWhiteGrayText2),false),3);
        TextView more=label(c,catalog?"＋":"⋮",25,color(Theme.key_windowBackgroundWhiteBlueText),false);more.setGravity(Gravity.CENTER);top.addView(more,new LinearLayout.LayoutParams(dp(36),dp(44)));
        add(wrap,top,0);String description=p.optString("description");
        if(!description.isEmpty())add(wrap,label(c,description,14,color(Theme.key_windowBackgroundWhiteBlackText),false),8);
        String action=p.optString("action"),id=p.optString("id");
        if(catalog){boolean exists=ToxicPluginRegistry.installed(currentAccount,id);more.setText(exists?"✓":"＋");top.setOnClickListener(v->{if(exists)alert("Плагин уже установлен.");else confirmInstall(p);});}
        else{
            boolean toggle=Arrays.asList(ToxicPluginRegistry.OPTIONS).contains(action);
            if(toggle){
                TextCheckCell check=new TextCheckCell(c);check.setTextAndCheck("Включён",enabled,false);check.setEnabled(ToxicgramRpc.pluginEngineEnabled(currentAccount));check.setOnClickListener(v->{if(!ToxicgramRpc.pluginEngineEnabled(currentAccount))return;try{ToxicPluginRegistry.enable(currentAccount,id,!enabled);render();}catch(Exception e){alert(e.getMessage());}});add(wrap,check,4);
            }else{TextView run=label(c,"Применить оформление",15,color(Theme.key_windowBackgroundWhiteBlueText),true);run.setPadding(0,dp(12),0,dp(8));run.setOnClickListener(v->{if(!ToxicgramRpc.pluginEngineEnabled(currentAccount)){alert("Сначала включите систему плагинов.");return;}new AlertDialog.Builder(getParentActivity()).setTitle(p.optString("name")).setMessage("Применить оформление профиля?").setNegativeButton("Отмена",null).setPositiveButton("Применить",(dlg,w)->ToxicgramRpc.setProfileEffect(currentAccount,action,(data,error)->alert(error==null?"Оформление сохранено.":error))).show();});add(wrap,run,0);}
            top.setOnClickListener(v->details(p));
        }
        return wrap;
    }
    private void details(JSONObject p){
        if(getParentActivity()==null)return;
        new AlertDialog.Builder(getParentActivity()).setTitle(p.optString("name")).setMessage("Автор: "+p.optString("author")+"\nВерсия: "+p.optString("version")+"\nID: "+p.optString("id")+"\n\nРазрешение:\n"+ToxicPluginRegistry.capability(p.optString("action"))+"\n\nНет доступа к токенам, сети или файлам приложения.").setNegativeButton("Закрыть",null).setNeutralButton("Удалить",(d,w)->new AlertDialog.Builder(getParentActivity()).setTitle("Удалить плагин?").setNegativeButton("Отмена",null).setPositiveButton("Удалить",(dlg,which)->{ToxicPluginRegistry.remove(currentAccount,p.optString("id"));render();}).show()).setPositiveButton("OK",null).show();
    }
    private void confirmInstall(JSONObject raw){
        try{
            JSONObject p=ToxicPluginRegistry.normalize(raw);
            new AlertDialog.Builder(getParentActivity()).setTitle("Установить "+p.optString("name")+"?").setMessage("Автор: "+p.optString("author")+"\nВерсия: "+p.optString("version")+"\n\nЗапрашивает возможность:\n"+ToxicPluginRegistry.capability(p.optString("action"))+"\n\nПосле установки плагин выключен.").setNegativeButton("Отмена",null).setPositiveButton("Установить",(d,w)->{try{ToxicPluginRegistry.install(currentAccount,p);catalog=false;query="";render();}catch(Exception e){alert(e.getMessage());}}).show();
        }catch(Exception e){alert(e.getMessage());}
    }
    private void pickFile(){
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT);intent.addCategory(Intent.CATEGORY_OPENABLE);intent.setType("*/*");
        try{startActivityForResult(intent,IMPORT);}catch(Exception e){alert("Не удалось открыть выбор файла.");}
    }
    @Override public void onActivityResultFragment(int requestCode,int resultCode,Intent data){
        super.onActivityResultFragment(requestCode,resultCode,data);
        if(requestCode!=IMPORT||resultCode!=Activity.RESULT_OK||data==null||data.getData()==null||getParentActivity()==null)return;
        android.net.Uri uri=data.getData();
        try(InputStream in=getParentActivity().getContentResolver().openInputStream(uri);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            if(in==null)throw new IOException("Не удалось открыть файл");
            byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1){if(out.size()+n>65536)throw new IOException("Файл превышает 64 КБ");out.write(buf,0,n);}
            String raw=new String(out.toByteArray(),StandardCharsets.UTF_8).trim();
            if(!raw.startsWith("{")){alert("Это не манифест Toxicgram API. Python и Elyx-плагины exteraGram пока не поддерживаются.");return;}
            confirmInstall(new JSONObject(raw));
        }catch(Exception e){alert("Ошибка импорта: "+e.getMessage());}
    }
}
