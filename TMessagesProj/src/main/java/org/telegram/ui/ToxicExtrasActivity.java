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
    private LinearLayout root, card;
    private final int page;
    public ToxicExtrasActivity(){this(0);}
    private ToxicExtrasActivity(int page){this.page=page;}
    private static final String[] TITLES={"Настройки Powergram","Основные","Оформление","Чаты","Режим призрака","Защита чатов","Архив сообщений"};
    private static final String[] EFFECTS={"none","aurora","gold","neon","ice"};
    private static final String[] EFFECT_NAMES={"Без эффектов","Северное сияние","Золотая рамка","Неоновый импульс","Ледяное свечение"};
    private int dp(float v){return AndroidUtilities.dp(v);}
    @Override public View createView(Context c){
        actionBar.setTitle(TITLES[page]);
        actionBar.setCastShadows(false);
        actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){@Override public void onItemClick(int id){if(id==-1)finishFragment();}});
        ScrollView scroll=new ScrollView(c);root=new LinearLayout(c);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(12),dp(8),dp(12),dp(24));scroll.addView(root);
        scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));fragmentView=scroll;
        switch(page){
            case 0:
                ImageView icon=new ImageView(c); icon.setImageResource(R.drawable.toxicgram_launcher_image); icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
                LinearLayout.LayoutParams ip=new LinearLayout.LayoutParams(dp(78),dp(78));ip.gravity=Gravity.CENTER_HORIZONTAL;ip.topMargin=dp(18);root.addView(icon,ip);
                TextView brand=new TextView(c);brand.setText("Powergram");brand.setTextSize(27);brand.setTypeface(Typeface.DEFAULT_BOLD);brand.setGravity(Gravity.CENTER);brand.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));brand.setPadding(0,dp(12),0,dp(4));root.addView(brand);
                TextView version=new TextView(c);version.setText("1.0 · Android");version.setTextSize(14);version.setGravity(Gravity.CENTER);version.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText2));root.addView(version);
                heading("Категории");
                row("Основные",()->presentFragment(new ToxicExtrasActivity(1)));
                row("Оформление",()->presentFragment(new ToxicExtrasActivity(2)));
                row("Чаты",()->presentFragment(new ToxicExtrasActivity(3)));
                row("Плагины",()->presentFragment(new ToxicPluginsActivity()));
                heading("Конфиденциальность");
                row("Режим призрака",()->presentFragment(new ToxicExtrasActivity(4)));
                row("Защита чатов",()->presentFragment(new ToxicExtrasActivity(5)));
                row("Архив сообщений",()->presentFragment(new ToxicExtrasActivity(6)));
                heading("Ссылки");
                row("Исходный код · GitHub",()->org.telegram.messenger.browser.Browser.openUrl(getParentActivity(),"https://github.com/Obiarqkw/Toxicgram/tree/powergram-android"));
                break;
            case 1:
                heading("Основные");
                displayToggle("Без округления чисел","exact_counts");
                hint("1,23 тыс. → 1 234. Для сокращённых счётчиков.");
                displayToggle("Время с секундами","seconds");
                hint("12:34 → 12:34:56 в сообщениях.");
                heading("Профиль");
                displayToggle("Относительное «был(а) в сети»","relative_seen");
                hint("Показывает минуты и часы для доступного точного времени последнего визита. Не раскрывает скрытый статус.");
                break;
            case 2:
                heading("Цветовая гамма");
                row("Темы и цвета оформления",()->presentFragment(new ThemeActivity(ThemeActivity.THEME_TYPE_BASIC)));
                hint("Использует настоящий редактор тем Powergram.");
                heading("Список чатов");
                row("Текст заголовка",this::editTitle);
                displayToggle("Скрыть плавающую кнопку создания чата","hide_fab");
                hint("Изменения вступят в силу при возвращении к списку чатов.");
                heading("Оформление профиля");
                row("Анимированная рамка и эффект",this::chooseEffect);
                break;
            case 3:
                heading("Чаты");
                displayToggle("Скрывать клавиатуру при прокрутке","hide_keyboard_scroll");
                heading("Сообщения");
                displayToggle("Иконка вместо «изменено»","edit_icon");
                displayToggle("Скрыть боковую кнопку «Поделиться»","hide_share");
                hint("Изменения отображаются при следующем открытии чата. Пересылка из меню сообщения остаётся доступна, если разрешена.");
                break;
            case 4:
                heading("Режим призрака");
                toggle("Режим призрака","ghost");
                hint("Не отправляет отметку о прочтении личных сообщений и не обновляет статус онлайн. Другие устройства могут показывать активность.");
                break;
            case 5:
                heading("Блокировка приложения");
                row("Код-пароль и блокировка",()->presentFragment(PasscodeActivity.determineOpenFragment()));
                heading("Список чатов");
                toggle("Скрыть список всех чатов","hide_chats");
                hint("Скрывает основной список, не удаляя переписки. Это не блокировка отдельного чата.");
                break;
            case 6:
                heading("Локальный архив");
                toggle("Архив удалённых сообщений","deleted");
                hint("Сохраняет до 250 ранее полученных текстов личных сообщений только на этом устройстве. Не восстанавливает непрочитанные серверные сообщения или медиа.");
                row("Удалённые сообщения",this::showDeleted);
                row("Очистить локальный архив",()->new AlertDialog.Builder(getParentActivity()).setTitle("Очистить архив?").setMessage("Сохранённые копии сообщений будут удалены с этого устройства.").setNegativeButton("Отмена",null).setPositiveButton("Очистить",(d,w)->ToxicgramRpc.clearDeleted(currentAccount)).show());
                break;
        }
        return fragmentView;
    }
    private void displayToggle(String title,String key){
        TextCheckCell cell=new TextCheckCell(root.getContext());
        cell.setTextAndCheck(title,org.telegram.messenger.PowergramSettings.enabled(key),true);
        cell.setOnClickListener(v->{boolean next=!org.telegram.messenger.PowergramSettings.enabled(key);org.telegram.messenger.PowergramSettings.set(key,next);cell.setChecked(next);});
        card.addView(cell,new LinearLayout.LayoutParams(-1,-2));
    }
    private void editTitle(){
        EditText input=new EditText(getParentActivity());
        input.setSingleLine(true);input.setText(org.telegram.messenger.PowergramSettings.title());
        input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(32)});
        input.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));
        LinearLayout wrap=new LinearLayout(getParentActivity());wrap.setPadding(dp(20),0,dp(20),0);wrap.addView(input,new LinearLayout.LayoutParams(-1,-2));
        new AlertDialog.Builder(getParentActivity()).setTitle("Текст заголовка").setView(wrap)
            .setNegativeButton("Отмена",null).setPositiveButton("Сохранить",(d,w)->{String value=input.getText().toString().trim();org.telegram.messenger.PowergramSettings.setTitle(value.isEmpty()?"Powergram":value);}).show();
    }
    private void heading(String title){TextView t=new TextView(root.getContext());t.setText(title);t.setTextSize(15);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlueText));t.setPadding(dp(20),dp(20),dp(16),dp(10));root.addView(t);card=new LinearLayout(root.getContext());card.setOrientation(LinearLayout.VERTICAL);GradientDrawable bg=new GradientDrawable();bg.setColor(Theme.getColor(Theme.key_windowBackgroundWhite));bg.setCornerRadius(dp(20));card.setBackground(bg);card.setClipToOutline(true);root.addView(card,new LinearLayout.LayoutParams(-1,-2));}
    private void hint(String title){TextView t=new TextView(root.getContext());t.setText(title);t.setTextSize(13);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText2));t.setPadding(dp(20),dp(8),dp(20),dp(12));card.addView(t);}
    private void toggle(String title,String key){
        TextCheckCell cell=new TextCheckCell(root.getContext());cell.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundWhite));cell.setTextAndCheck(title,ToxicgramRpc.option(currentAccount,key),true);
        cell.setOnClickListener(v->{boolean next=!ToxicgramRpc.option(currentAccount,key);ToxicgramRpc.setOption(currentAccount,key,next);cell.setChecked(next);});card.addView(cell,new LinearLayout.LayoutParams(-1,-2));
    }
    private void row(String title,Runnable action){addRow(card,title,action);}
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
