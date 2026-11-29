package org.telegram.ui;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.*;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.R;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.*;
import org.telegram.ui.Cells.TextCheckCell;
import org.telegram.ui.Cells.TextSettingsCell;
import java.util.Arrays;

/** Independent implementation using the Telegram UI and AyuGram privacy design as references. */
public class ToxicExtrasActivity extends BaseFragment {
    private LinearLayout root, plugins;
    private static final String[] EFFECTS={"none","aurora","gold","neon","ice"};
    private static final String[] EFFECT_NAMES={"Без эффектов","Северное сияние","Золотая рамка","Неоновый импульс","Ледяное свечение"};
    private int dp(float v){return AndroidUtilities.dp(v);}
    @Override public View createView(Context c){
        actionBar.setTitle("Toxicgram");
        actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){@Override public void onItemClick(int id){if(id==-1)finishFragment();}});
        ScrollView scroll=new ScrollView(c);root=new LinearLayout(c);root.setOrientation(LinearLayout.VERTICAL);scroll.addView(root);
        scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));fragmentView=scroll;
        heading("Конфиденциальность");
        toggle("Режим призрака","ghost");
        hint("Не отправляет отметку о прочтении личных сообщений и не обновляет статус онлайн. Другие устройства могут показывать активность.");
        toggle("Архив удалённых сообщений","deleted");
        hint("Сохраняет до 250 ранее полученных текстов личных сообщений только на этом устройстве. Не восстанавливает непрочитанные серверные сообщения или медиа.");
        row("Удалённые сообщения",this::showDeleted);
        row("Очистить локальный архив",()->{new AlertDialog.Builder(getParentActivity()).setTitle("Очистить архив?").setMessage("Сохранённые копии сообщений будут удалены с этого устройства.").setNegativeButton("Отмена",null).setPositiveButton("Очистить",(d,w)->ToxicgramRpc.clearDeleted(currentAccount)).show();});
        toggle("Скрыть список всех чатов","hide_chats");
        hint("Скрывает основной список на экране, не удаляя переписки. Это не блокировка приложения.");
        heading("Оформление профиля");
        row("Анимированная рамка и эффект",this::chooseEffect);
        heading("Плагины");
        hint("Безопасные декларативные плагины JSON. Только заранее разрешённые действия; без выполнения чужого кода и доступа к токенам.");
        row("Импортировать плагин",this::importPlugin);
        plugins=new LinearLayout(c);plugins.setOrientation(LinearLayout.VERTICAL);root.addView(plugins);renderPlugins();
        return fragmentView;
    }
    private void heading(String title){TextView t=new TextView(root.getContext());t.setText(title);t.setTextSize(15);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlueText));t.setPadding(dp(20),dp(20),dp(16),dp(10));root.addView(t);}
    private void hint(String title){TextView t=new TextView(root.getContext());t.setText(title);t.setTextSize(13);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText2));t.setPadding(dp(20),dp(8),dp(20),dp(12));root.addView(t);}
    private void toggle(String title,String key){
        TextCheckCell cell=new TextCheckCell(root.getContext());cell.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundWhite));cell.setTextAndCheck(title,ToxicgramRpc.option(currentAccount,key),true);
        cell.setOnClickListener(v->{boolean next=!ToxicgramRpc.option(currentAccount,key);ToxicgramRpc.setOption(currentAccount,key,next);cell.setChecked(next);});root.addView(cell,new LinearLayout.LayoutParams(-1,-2));
    }
    private void row(String title,Runnable action){addRow(root,title,action);}
    private void addRow(LinearLayout parent,String title,Runnable action){TextSettingsCell cell=new TextSettingsCell(parent.getContext());cell.setText(title,true);cell.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundWhite));cell.setOnClickListener(v->action.run());parent.addView(cell,new LinearLayout.LayoutParams(-1,-2));}
    private void showDeleted(){
        JSONArray data=ToxicgramRpc.deletedTexts(currentAccount);StringBuilder out=new StringBuilder();
        for(int i=data.length()-1;i>=0;i--){JSONObject r=data.optJSONObject(i);if(r!=null)out.append(r.optString("sender")).append(" • ").append(new java.text.SimpleDateFormat("dd.MM HH:mm",java.util.Locale.getDefault()).format(new java.util.Date(r.optLong("date")*1000L))).append("\n").append(r.optString("text")).append("\n\n");}
        new AlertDialog.Builder(getParentActivity()).setTitle("Удалённые сообщения").setMessage(out.length()==0?"Нет сохранённых удалённых сообщений.":out.toString()).setPositiveButton("Закрыть",null).show();
    }
    private void chooseEffect(){
        new AlertDialog.Builder(getParentActivity()).setTitle("Оформление профиля").setItems(EFFECT_NAMES,(d,w)->applyEffect(EFFECTS[w])).show();
    }
    private void applyEffect(String effect){ToxicgramRpc.setProfileEffect(currentAccount,effect,(data,error)->{if(getParentActivity()!=null)new AlertDialog.Builder(getParentActivity()).setMessage(error==null?"Оформление сохранено.":"Ошибка: "+error).setPositiveButton("OK",null).show();});}
    private JSONArray installed(){try{return new JSONArray(ToxicgramRpc.extraPlugins(currentAccount));}catch(Exception e){return new JSONArray();}}
    private void importPlugin(){
        EditText field=new EditText(getParentActivity());field.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));field.setHint("{\"name\":\"Ghost\",\"action\":\"ghost\"}");field.setMinLines(3);
        new AlertDialog.Builder(getParentActivity()).setTitle("Импорт JSON").setView(field).setNegativeButton("Отмена",null).setPositiveButton("Добавить",(d,w)->{
            try{String raw=field.getText().toString();if(raw.length()>2048)throw new Exception();JSONObject p=new JSONObject(raw);String name=p.getString("name").trim(),action=p.getString("action");if(name.isEmpty()||name.length()>48||!Arrays.asList("ghost","hide_chats","deleted","aurora","gold","neon","ice","none").contains(action))throw new Exception();
                JSONArray list=installed();if(list.length()>=20)throw new Exception();list.put(new JSONObject().put("name",name).put("action",action));ToxicgramRpc.setExtraPlugins(currentAccount,list.toString());renderPlugins();
            }catch(Exception e){new AlertDialog.Builder(getParentActivity()).setMessage("Недопустимый манифест. Поддерживаются name и action из списка разрешённых действий.").setPositiveButton("OK",null).show();}
        }).show();
    }
    private void renderPlugins(){
        plugins.removeAllViews();JSONArray list=installed();for(int i=0;i<list.length();i++){JSONObject p=list.optJSONObject(i);if(p==null)continue;final int index=i;String action=p.optString("action");addRow(plugins,p.optString("name"),()->new AlertDialog.Builder(getParentActivity()).setTitle(p.optString("name")).setMessage("Действие: "+action).setPositiveButton("Выполнить",(d,w)->{
            if(Arrays.asList("ghost","hide_chats","deleted").contains(action)){ToxicgramRpc.setOption(currentAccount,action,!ToxicgramRpc.option(currentAccount,action));finishFragment();}else if(Arrays.asList(EFFECTS).contains(action))applyEffect(action);
        }).setNeutralButton("Удалить",(d,w)->{JSONArray current=installed();current.remove(index);ToxicgramRpc.setExtraPlugins(currentAccount,current.toString());renderPlugins();}).setNegativeButton("Отмена",null).show());}
    }
    public static void drawEffect(View view,Canvas canvas,String effect){
        if(effect==null||effect.equals("none")||view.getWidth()<10||view.getHeight()<10)return;
        float w=view.getWidth(),h=view.getHeight(),cx=w/2,cy=h/2,r=Math.min(w,h)/2-AndroidUtilities.dp(3);
        int[] colors=effect.equals("gold")?new int[]{0xffffba37,0xfffff4ad,0xffbb6b12,0xffffba37}:effect.equals("ice")?new int[]{0xff32baff,0xffdcffff,0xff5e8bff,0xff32baff}:effect.equals("neon")?new int[]{0xff95ff00,0xff11f4c7,0xff6f23ff,0xff95ff00}:new int[]{0xff00cf9d,0xff63beff,0xffbe5cff,0xff00cf9d};
        float angle=(android.os.SystemClock.uptimeMillis()%5000)*360f/5000f;
        Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(AndroidUtilities.dp(3));
        SweepGradient shader=new SweepGradient(cx,cy,colors,null);Matrix m=new Matrix();m.setRotate(angle,cx,cy);shader.setLocalMatrix(m);p.setShader(shader);canvas.drawCircle(cx,cy,r,p);
        p.setShader(null);p.setStyle(Paint.Style.FILL);for(int i=0;i<5;i++){double a=Math.toRadians(angle+i*72);p.setColor(colors[i%3]);canvas.drawCircle(cx+(float)Math.cos(a)*r,cy+(float)Math.sin(a)*r,AndroidUtilities.dp(1.6f),p);}
        view.postInvalidateDelayed(40);
    }
}
