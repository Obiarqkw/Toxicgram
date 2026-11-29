package org.telegram.ui.Wallet;

import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import android.text.InputType;
import org.json.*;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.R;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.*;
import org.telegram.ui.Components.EditTextBoldCursor;
import org.telegram.ui.Stories.recorder.ButtonWithCounterView;
import java.math.BigDecimal;
import java.text.DateFormat;
import java.util.Date;
import java.util.UUID;

public class ToxicMoneyActivity extends BaseFragment {
    private TextView balance,stars,rateLabel,historyStatus;
    private LinearLayout history,filters;
    private ButtonWithCounterView transfer,exchange,refresh;
    private int rate,filter;
    private long grams;
    private boolean busy;
    private JSONArray transactions=new JSONArray();
    private String pendingFingerprint="",pendingId="";
    private final String initialRecipient;
    public ToxicMoneyActivity(){this("");}
    public ToxicMoneyActivity(String initialRecipient){this.initialRecipient=initialRecipient;}
    private int dp(float n){return AndroidUtilities.dp(n);}
    private int ink(){return Theme.getColor(Theme.key_windowBackgroundWhiteBlackText);}
    private int muted(){return Theme.getColor(Theme.key_windowBackgroundWhiteGrayText2);}
    private int blue(){return Theme.getColor(Theme.key_windowBackgroundWhiteBlueText);}
    private int panel(){return Theme.getColor(Theme.key_windowBackgroundWhite);}
    private GradientDrawable round(int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    private TextView label(Context c,String value,int size,int color,boolean bold){
        TextView t=new TextView(c);t.setText(value);t.setTextSize(size);t.setTextColor(color);
        if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));return t;
    }
    private LinearLayout column(Context c){LinearLayout v=new LinearLayout(c);v.setOrientation(LinearLayout.VERTICAL);return v;}
    private void add(LinearLayout parent,View v,int height,int top){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,height<0?height:dp(height));p.topMargin=dp(top);parent.addView(v,p);
    }
    private ButtonWithCounterView action(Context c,LinearLayout parent,String title,Runnable run,boolean filled){
        ButtonWithCounterView b=new ButtonWithCounterView(c,filled,getResourceProvider()).setRound();
        b.setText(title,false);b.setOnClickListener(v->run.run());
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,dp(48),1);p.leftMargin=dp(4);p.rightMargin=dp(4);parent.addView(b,p);
        return b;
    }
    @Override public View createView(Context context){
        actionBar.setTitle("Money");
        actionBar.setCastShadows(false);
        actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){
            @Override public void onItemClick(int id){if(id==-1)finishFragment();}
        });
        ScrollView scroll=new ScrollView(context);scroll.setFillViewport(true);scroll.setClipToPadding(false);
        scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));
        LinearLayout root=column(context);root.setPadding(dp(16),dp(10),dp(16),dp(24));scroll.addView(root);

        LinearLayout card=column(context);card.setGravity(Gravity.CENTER_HORIZONTAL);card.setPadding(dp(16),dp(12),dp(16),dp(22));
        GradientDrawable gradient=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff237be0,0xff1754a4,0xff163565});gradient.setCornerRadius(dp(24));card.setBackground(gradient);
        WalletDiamondView diamond=new WalletDiamondView(context,104);
        card.addView(diamond,new LinearLayout.LayoutParams(dp(104),dp(104)));
        TextView subtitle=label(context,"Баланс Gram",15,0xffd7eaff,false);subtitle.setGravity(Gravity.CENTER);add(card,subtitle,-2,0);
        balance=label(context,"—",40,Color.WHITE,true);balance.setGravity(Gravity.CENTER);add(card,balance,-2,4);
        rateLabel=label(context,"Виртуальный кошелёк Toxicgram",14,0xffd7eaff,false);rateLabel.setGravity(Gravity.CENTER);add(card,rateLabel,-2,6);
        add(root,card,-2,0);

        LinearLayout buttons=new LinearLayout(context);
        transfer=action(context,buttons,"Отправить",()->openForm("transfer"),true);
        exchange=action(context,buttons,"Обменять",this::chooseExchange,true);
        add(root,buttons,48,12);

        LinearLayout starCard=column(context);starCard.setPadding(dp(16),dp(13),dp(16),dp(13));starCard.setBackground(round(panel(),16));
        TextView starLabel=label(context,"Stars",14,muted(),false);add(starCard,starLabel,-2,0);
        stars=label(context,"—",25,ink(),true);add(starCard,stars,-2,3);add(root,starCard,-2,12);
        TextView note=label(context,"Gram — виртуальная валюта Toxicgram. Не является TON, не выводится в реальные деньги.",13,muted(),false);
        note.setPadding(dp(4),0,dp(4),0);add(root,note,-2,12);

        LinearLayout heading=new LinearLayout(context);heading.setGravity(Gravity.CENTER_VERTICAL);
        TextView title=label(context,"История операций",20,ink(),true);heading.addView(title,new LinearLayout.LayoutParams(0,-2,1));
        refresh=new ButtonWithCounterView(context,false,getResourceProvider()).setRound();refresh.setText("Обновить",false);
        refresh.setOnClickListener(v->load());heading.addView(refresh,new LinearLayout.LayoutParams(dp(100),dp(38)));add(root,heading,42,20);
        filters=new LinearLayout(context);filters.setPadding(dp(4),dp(4),dp(4),dp(4));filters.setBackground(round(panel(),20));add(root,filters,42,6);
        renderFilters();
        history=column(context);history.setBackground(round(panel(),16));history.setPadding(0,dp(4),0,dp(4));add(root,history,-2,10);
        historyStatus=label(context,"Загрузка…",15,muted(),false);historyStatus.setGravity(Gravity.CENTER);historyStatus.setPadding(dp(16),dp(24),dp(16),dp(24));history.addView(historyStatus);
        fragmentView=scroll;load();return fragmentView;
    }
    private String fmt(long n){return BigDecimal.valueOf(n,3).stripTrailingZeros().toPlainString();}
    private void renderFilters(){
        filters.removeAllViews();String[] titles={"Все","Входящие","Исходящие"};
        for(int i=0;i<titles.length;i++){final int f=i;
            TextView t=label(filters.getContext(),titles[i],14,f==filter?blue():muted(),true);t.setGravity(Gravity.CENTER);
            if(f==filter)t.setBackground(round(Theme.getColor(Theme.key_listSelector),16));
            filters.addView(t,new LinearLayout.LayoutParams(0,-1,1));t.setOnClickListener(v->{filter=f;renderFilters();renderHistory();});
        }
    }
    private void renderHistory(){
        if(history==null)return;
        Context c=history.getContext();history.removeAllViews();int count=0;
        for(int i=0;i<transactions.length();i++){
            JSONObject r=transactions.optJSONObject(i);if(r==null)continue;
            long delta=r.optLong("gram_delta");if(filter==1&&delta<=0||filter==2&&delta>=0)continue;
            if(count++>0){View line=new View(c);line.setBackgroundColor(Theme.getColor(Theme.key_divider));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,1);lp.leftMargin=dp(68);history.addView(line,lp);}
            LinearLayout row=new LinearLayout(c);row.setGravity(Gravity.CENTER_VERTICAL);row.setPadding(dp(14),dp(10),dp(14),dp(10));
            int color=delta>0?0xff3da66a:blue();
            TextView icon=label(c,delta>0?"↓":"↑",24,Color.WHITE,true);icon.setGravity(Gravity.CENTER);icon.setBackground(round(color,22));row.addView(icon,new LinearLayout.LayoutParams(dp(44),dp(44)));
            LinearLayout detail=column(c);LinearLayout.LayoutParams info=new LinearLayout.LayoutParams(0,-2,1);info.leftMargin=dp(12);row.addView(detail,info);
            String kind=r.optString("kind");String name=kind.equals("transfer_in")?"Получение":kind.equals("transfer_out")?"Перевод":kind.equals("admin_adjust")?"Корректировка":"Обмен";
            add(detail,label(c,name,16,ink(),true),-2,0);
            String date=DateFormat.getDateTimeInstance(DateFormat.SHORT,DateFormat.SHORT).format(new Date(r.optLong("created")*1000L));
            String peer=r.optString("peer");add(detail,label(c,peer.isEmpty()?date:peer+" · "+date,12,muted(),false),-2,3);
            LinearLayout money=column(c);money.setGravity(Gravity.END);TextView sum=label(c,(delta>0?"+":"")+fmt(delta),17,color,true);sum.setGravity(Gravity.END);money.addView(sum);
            TextView unit=label(c,r.optLong("stars_delta")!=0?(r.optLong("stars_delta")>0?"+":"")+r.optLong("stars_delta")+" Stars":"Gram",12,muted(),false);unit.setGravity(Gravity.END);money.addView(unit);row.addView(money);
            history.addView(row,new LinearLayout.LayoutParams(-1,-2));
        }
        if(count==0){historyStatus.setText("Нет операций");history.addView(historyStatus);}
    }
    private void enabled(boolean value){
        busy=!value;transfer.setEnabled(value&&rate>0);exchange.setEnabled(value&&rate>0);refresh.setEnabled(value);
    }
    private void load(){
        if(busy)return;enabled(false);
        ToxicgramRpc.moneyRequest(currentAccount,"GET","",null,(data,error)->{
            if(error!=null){rateLabel.setText(error);enabled(true);return;}
            rate=data.optInt("stars_per_gram");grams=data.optLong("gram_milli");
            balance.setText(fmt(grams));stars.setText("★ "+data.optLong("stars"));rateLabel.setText("1 Gram = "+rate+" Stars");
            ToxicgramRpc.moneyRequest(currentAccount,"GET","/history",null,(h,e)->{
                if(e!=null){history.removeAllViews();historyStatus.setText(e);history.addView(historyStatus);}
                else{transactions=h.optJSONArray("transactions");if(transactions==null)transactions=new JSONArray();renderHistory();}
                enabled(true);
            });
        });
    }
    private void chooseExchange(){
        if(busy||rate<=0||getParentActivity()==null)return;
        BottomSheet.Builder builder=new BottomSheet.Builder(getParentActivity(),false,getResourceProvider());
        builder.setTitle("Обмен валют");
        LinearLayout content=column(getParentActivity());content.setPadding(dp(16),0,dp(16),dp(12));
        final BottomSheet[] sheet=new BottomSheet[1];
        for(String kind:new String[]{"stars_to_gram","gram_to_stars"}){
            TextView option=label(getParentActivity(),kind.equals("stars_to_gram")?"Stars → Gram":"Gram → Stars",18,ink(),true);
            option.setGravity(Gravity.CENTER_VERTICAL);option.setPadding(dp(16),0,dp(16),0);option.setBackground(round(panel(),14));add(content,option,54,8);
            option.setOnClickListener(v->{sheet[0].dismiss();AndroidUtilities.runOnUIThread(()->openForm(kind),200);});
        }
        builder.setCustomView(content);sheet[0]=builder.show();
    }
    private EditTextBoldCursor field(Context c,String hint,boolean amount){
        EditTextBoldCursor edit=new EditTextBoldCursor(c);edit.setTextColor(ink());edit.setHintTextColor(muted());edit.setHint(hint);
        edit.setTextSize(amount?28:17);edit.setSingleLine(true);edit.setCursorColor(blue());
        edit.setPadding(dp(14),0,dp(14),0);edit.setBackground(round(Theme.getColor(Theme.key_windowBackgroundGray),14));
        if(amount)edit.setInputType(InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_FLAG_DECIMAL);return edit;
    }
    private void openForm(String kind){
        if(busy||rate<=0||getParentActivity()==null)return;
        Context c=getParentActivity();boolean send=kind.equals("transfer");
        BottomSheet.Builder builder=new BottomSheet.Builder(c,true,getResourceProvider());
        builder.setTitle(send?"Отправить Gram":kind.equals("stars_to_gram")?"Получить Gram":"Получить Stars");
        LinearLayout content=column(c);content.setPadding(dp(20),dp(6),dp(20),dp(20));
        add(content,label(c,send?"Доступно: "+fmt(grams)+" Gram":"Курс: 1 Gram = "+rate+" Stars",15,muted(),false),-2,0);
        EditTextBoldCursor recipient=field(c,"@username или номер",false);recipient.setText(initialRecipient);
        if(send)add(content,recipient,54,14);
        EditTextBoldCursor amount=field(c,"0 Gram",true);add(content,amount,68,14);
        TextView error=label(c,"",14,0xffd34b4b,false);add(content,error,-2,4);
        ButtonWithCounterView confirm=new ButtonWithCounterView(c,getResourceProvider()).setRound();confirm.setText("Продолжить",false);add(content,confirm,48,12);
        final BottomSheet[] sheet=new BottomSheet[1];
        confirm.setOnClickListener(v->{
            try{
                long milli=new BigDecimal(amount.getText().toString().trim().replace(',','.')).movePointRight(3).longValueExact();
                if(milli<=0||milli>1000000000000L)throw new IllegalArgumentException();
                String peer=recipient.getText().toString().trim();JSONObject body=new JSONObject();String description;
                if(send){if(peer.isEmpty()||milli>grams)throw new IllegalArgumentException();body.put("recipient",peer).put("gram_milli",milli);description="Отправить "+fmt(milli)+" Gram пользователю "+peer+"?";}
                else{if(milli%1000!=0||milli/1000>1000000)throw new IllegalArgumentException();body.put("direction",kind).put("grams",milli/1000).put("expected_rate",rate);description=kind.equals("stars_to_gram")?"Обменять "+(milli/1000*rate)+" Stars на "+fmt(milli)+" Gram?":"Обменять "+fmt(milli)+" Gram на "+(milli/1000*rate)+" Stars?";}
                String fingerprint=kind+body.toString();if(!fingerprint.equals(pendingFingerprint)){pendingFingerprint=fingerprint;pendingId=UUID.randomUUID().toString();}
                body.put("request_id",pendingId);sheet[0].dismiss();
                new AlertDialog.Builder(getParentActivity()).setTitle("Подтверждение").setMessage(description).setNegativeButton("Отмена",null).setPositiveButton("Подтвердить",(d,w)->{
                    if(busy)return;enabled(false);
                    ToxicgramRpc.moneyRequest(currentAccount,"POST",send?"/transfer":"/exchange",body,(result,failure)->{
                        enabled(true);
                        if(failure==null){pendingFingerprint="";pendingId="";load();}
                        else if(getParentActivity()!=null)new AlertDialog.Builder(getParentActivity()).setTitle("Money").setMessage(failure).setPositiveButton("OK",null).show();
                    });
                }).show();
            }catch(Exception e){error.setText(send?"Проверьте получателя, сумму и баланс.":"Введите целое количество Gram.");}
        });
        builder.setCustomView(content);sheet[0]=builder.show();
    }
}
