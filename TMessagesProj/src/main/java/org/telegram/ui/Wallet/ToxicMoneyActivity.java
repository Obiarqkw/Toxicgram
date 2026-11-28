package org.telegram.ui.Wallet;

import android.content.Context;
import android.view.View;
import android.widget.*;
import android.text.InputType;
import org.json.*;
import org.telegram.messenger.AndroidUtilities;
import org.telegram.tgnet.ToxicgramRpc;
import org.telegram.ui.ActionBar.*;
import java.math.BigDecimal;
import java.util.UUID;

public class ToxicMoneyActivity extends BaseFragment {
    private TextView balance,history;
    private EditText recipient,amount;
    private Button transfer,buy,sell,refresh;
    private int rate;
    private boolean busy;
    private String pendingFingerprint="",pendingId="";
    private final String initialRecipient;
    public ToxicMoneyActivity(){this("");}
    public ToxicMoneyActivity(String initialRecipient){this.initialRecipient=initialRecipient;}
    @Override public View createView(Context context){
        actionBar.setTitle("Money");
        actionBar.setBackButtonImage(org.telegram.messenger.R.drawable.ic_ab_back);
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick(){
            @Override public void onItemClick(int id){if(id==-1)finishFragment();}
        });
        ScrollView scroll=new ScrollView(context);
        LinearLayout layout=new LinearLayout(context);layout.setOrientation(LinearLayout.VERTICAL);
        int p=AndroidUtilities.dp(18);layout.setPadding(p,p,p,p);scroll.addView(layout);
        scroll.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundWhite));
        TextView disclaimer=text(context,"Gram — внутренняя виртуальная валюта Toxicgram. Не TON, не криптовалюта, без вывода реальных денег.",14);
        layout.addView(disclaimer);
        balance=text(context,"Загрузка баланса…",24);layout.addView(balance);
        recipient=new EditText(context);recipient.setSingleLine(true);recipient.setHint("@username или номер");recipient.setText(initialRecipient);layout.addView(recipient);
        amount=new EditText(context);amount.setSingleLine(true);amount.setHint("Количество Gram");amount.setInputType(InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_FLAG_DECIMAL);layout.addView(amount);
        transfer=button(context,layout,"Отправить Gram",()->perform("transfer"));
        buy=button(context,layout,"Обменять Stars на Gram",()->perform("stars_to_gram"));
        sell=button(context,layout,"Обменять Gram на Stars",()->perform("gram_to_stars"));
        refresh=button(context,layout,"Обновить",()->load());
        layout.addView(text(context,"История операций",20));
        history=text(context,"",15);layout.addView(history);
        fragmentView=scroll;load();return fragmentView;
    }
    private TextView text(Context c,String value,int size){TextView t=new TextView(c);t.setText(value);t.setTextSize(size);t.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText));t.setPadding(0,AndroidUtilities.dp(12),0,AndroidUtilities.dp(12));return t;}
    private Button button(Context c,LinearLayout parent,String title,Runnable run){Button b=new Button(c);b.setText(title);b.setAllCaps(false);parent.addView(b);b.setOnClickListener(v->run.run());return b;}
    private String fmt(long n){return BigDecimal.valueOf(n,3).stripTrailingZeros().toPlainString();}
    private void enabled(boolean value){busy=!value;transfer.setEnabled(value);buy.setEnabled(value);sell.setEnabled(value);refresh.setEnabled(value);}
    private void load(){
        if(busy)return;enabled(false);
        ToxicgramRpc.moneyRequest(currentAccount,"GET","",null,(data,error)->{
            if(error!=null){balance.setText(error);enabled(true);return;}
            rate=data.optInt("stars_per_gram");balance.setText(fmt(data.optLong("gram_milli"))+" Gram\n"+data.optLong("stars")+" Stars\n1 Gram = "+rate+" Stars");
            ToxicgramRpc.moneyRequest(currentAccount,"GET","/history",null,(h,e)->{
                if(e!=null){history.setText(e);}else{
                    JSONArray rows=h.optJSONArray("transactions");StringBuilder sb=new StringBuilder();
                    if(rows!=null)for(int i=0;i<rows.length();i++){JSONObject row=rows.optJSONObject(i);if(row==null)continue;
                        String k=row.optString("kind");String title=k.equals("transfer_in")?"Получение":k.equals("transfer_out")?"Перевод":k.equals("admin_adjust")?"Администратор":"Обмен";
                        sb.append(title).append("  ").append(fmt(row.optLong("gram_delta"))).append(" Gram");
                        if(row.optLong("stars_delta")!=0)sb.append(" / ").append(row.optLong("stars_delta")).append(" Stars");
                        if(!row.optString("peer").isEmpty())sb.append("\n").append(row.optString("peer"));
                        sb.append("\n\n");
                    }
                    history.setText(sb.length()==0?"Нет операций":sb.toString());
                }
                enabled(true);
            });
        });
    }
    private void perform(String kind){
        if(busy||rate<=0)return;
        try{
            BigDecimal value=new BigDecimal(amount.getText().toString().trim().replace(',','.'));
            long milli=value.movePointRight(3).longValueExact();
            if(milli<=0||milli>1000000000000L)throw new IllegalArgumentException();
            String peer=recipient.getText().toString().trim();
            JSONObject body=new JSONObject();
            String description;
            if(kind.equals("transfer")){
                if(peer.isEmpty())throw new IllegalArgumentException();
                body.put("recipient",peer).put("gram_milli",milli);
                description="Отправить "+fmt(milli)+" Gram пользователю "+peer+"?";
            }else{
                if(milli%1000!=0||milli/1000>1000000)throw new IllegalArgumentException();
                body.put("direction",kind).put("grams",milli/1000).put("expected_rate",rate);
                description=kind.equals("stars_to_gram")?"Обменять "+(milli/1000*rate)+" Stars на "+fmt(milli)+" Gram?":"Обменять "+fmt(milli)+" Gram на "+(milli/1000*rate)+" Stars?";
            }
            String fingerprint=kind+body.toString();
            if(!fingerprint.equals(pendingFingerprint)){pendingFingerprint=fingerprint;pendingId=UUID.randomUUID().toString();}
            body.put("request_id",pendingId);
            new AlertDialog.Builder(getParentActivity()).setTitle("Подтверждение").setMessage(description).setNegativeButton("Отмена",null).setPositiveButton("Подтвердить",(d,w)->{
                enabled(false);
                ToxicgramRpc.moneyRequest(currentAccount,"POST",kind.equals("transfer")?"/transfer":"/exchange",body,(result,error)->{
                    enabled(true);
                    if(error==null){pendingFingerprint="";pendingId="";amount.setText("");load();}
                    else new AlertDialog.Builder(getParentActivity()).setTitle("Money").setMessage(error).setPositiveButton("OK",null).show();
                });
            }).show();
        }catch(Exception e){new AlertDialog.Builder(getParentActivity()).setTitle("Money").setMessage("Введите корректную сумму и получателя. Обмен доступен целыми Gram.").setPositiveButton("OK",null).show();}
    }
}
