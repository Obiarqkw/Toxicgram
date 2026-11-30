package org.telegram.ui;

import android.content.Context;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.ProgressBar;
import android.graphics.Typeface;
import org.json.JSONObject;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.R;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.ActionBar;
import org.telegram.ui.ActionBar.BaseFragment;
import org.telegram.ui.ActionBar.Theme;
import org.telegram.ui.Cells.TextSettingsCell;

public class ToxicRewardsActivity extends BaseFragment {
    private TextView progress, description;
    private ProgressBar bar;
    private TextSettingsCell opt, claim;
    private boolean enabled, loaded, busy;
    private int available;
    private final Runnable refresh=()->load("GET","",null);
    @Override public View createView(Context context){
        actionBar.setTitle("Розыгрыши");
        actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){@Override public void onItemClick(int id){if(id==-1)finishFragment();}});
        ScrollView scroll=new ScrollView(context);
        scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));
        LinearLayout root=new LinearLayout(context);root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(AndroidUtilities.dp(16),AndroidUtilities.dp(20),AndroidUtilities.dp(16),AndroidUtilities.dp(24));
        scroll.addView(root);
        TextView title=new TextView(context);title.setText("🎁 Бесплатные награды");title.setTextSize(24);title.setTypeface(Typeface.DEFAULT,Typeface.BOLD);title.setGravity(Gravity.CENTER);title.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));root.addView(title);
        description=new TextView(context);description.setTextSize(14);description.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteGrayText2));description.setPadding(0,AndroidUtilities.dp(16),0,AndroidUtilities.dp(16));description.setText("Участие добровольное. Без покупок или ставок. После включения сервер учитывает активность приложения. Загрузка условий наград…");root.addView(description);
        progress=new TextView(context);progress.setTextSize(18);progress.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));progress.setText("Загрузка…");root.addView(progress);
        bar=new ProgressBar(context,null,android.R.attr.progressBarStyleHorizontal);bar.setMax(1800);root.addView(bar,new LinearLayout.LayoutParams(-1,AndroidUtilities.dp(24)));
        opt=new TextSettingsCell(context);root.addView(opt,new LinearLayout.LayoutParams(-1,-2));opt.setText("Загрузка…",true);opt.setOnClickListener(v->{if(!loaded||busy)return;JSONObject body=new JSONObject();try{body.put("enabled",!enabled);}catch(Exception e){return;}load("PUT","",body);});
        claim=new TextSettingsCell(context);root.addView(claim,new LinearLayout.LayoutParams(-1,-2));claim.setText("Забрать награду",true);claim.setOnClickListener(v->{if(loaded&&!busy&&available>0)load("POST","/claim",null);});
        TextSettingsCell update=new TextSettingsCell(context);update.setText("Обновить прогресс",false);root.addView(update,new LinearLayout.LayoutParams(-1,-2));update.setOnClickListener(v->load("GET","",null));
        for(TextSettingsCell cell:new TextSettingsCell[]{opt,claim,update})cell.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundWhite));
        fragmentView=scroll;load("GET","",null);return fragmentView;
    }
    private void load(String method,String path,JSONObject body){
        if(busy||progress==null)return;busy=true;
        ToxicgramRpc.rewardRequest(currentAccount,method,path,body,(data,error)->{
            busy=false;if(progress==null||getParentActivity()==null)return;
            if(error!=null||data==null){progress.setText(error==null?"Не удалось загрузить прогресс":error);return;}
            loaded=true;enabled=data.optBoolean("enabled");available=data.optInt("available");int seconds=data.optInt("seconds"),max=data.optInt("daily_cap_seconds",1800);
            int step=Math.max(1,data.optInt("step_seconds",600)),stars=data.optInt("step_stars",0);
            description.setText("Участие добровольное. Без покупок или ставок. После включения сервер учитывает активность приложения. "+(step/60)+" минут — "+stars+" Toxic Stars, максимум "+((long)(max/step)*stars)+" Toxic Stars в день; после "+(step/60)+" минут можно участвовать в бесплатном розыгрыше подарков. Новый день в 00:00 UTC.");
            bar.setMax(max);bar.setProgress(seconds);
            progress.setText((seconds/60)+" / "+(max/60)+" мин • доступно "+available+" ⭐"+(data.optInt("credited")>0?"\nПолучено: "+data.optInt("credited")+" ⭐":""));
            opt.setText(enabled?"Отключить участие":"Включить участие",true);
            claim.setText(available>0?"Забрать "+available+" Stars":"Награда пока недоступна",true);
            AndroidUtilities.cancelRunOnUIThread(refresh);AndroidUtilities.runOnUIThread(refresh,15000);
        });
    }
    @Override public void onFragmentDestroy(){AndroidUtilities.cancelRunOnUIThread(refresh);progress=null;super.onFragmentDestroy();}
}
