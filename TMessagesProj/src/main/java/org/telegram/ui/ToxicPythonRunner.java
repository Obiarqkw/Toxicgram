package org.telegram.ui;

import android.content.*;
import android.os.*;

/** Main-process client. No account tokens or message data are passed to Python. */
public final class ToxicPythonRunner {
    public interface Callback { void done(String result,String error); }
    private final Context context;
    private final Handler main=new Handler(Looper.getMainLooper());
    private ServiceConnection connection;
    private boolean bound,finished;
    private Callback callback;
    private final Runnable timeout=()->finish(null,"Время выполнения истекло (30 секунд).");
    public ToxicPythonRunner(Context context){this.context=context.getApplicationContext();}
    public void run(String source,Callback done){
        callback=done;
        Messenger reply=new Messenger(new Handler(Looper.getMainLooper(),msg->{
            if(msg.what==ToxicPythonService.RESULT){Bundle b=msg.getData();finish(b.getString("result"),b.getString("error"));}return true;
        }));
        connection=new ServiceConnection(){
            @Override public void onServiceConnected(ComponentName name,IBinder binder){
                if(finished)return;
                try{
                    Message m=Message.obtain(null,ToxicPythonService.RUN);Bundle b=new Bundle();b.putString("source",source);m.setData(b);m.replyTo=reply;
                    new Messenger(binder).send(m);
                }catch(Exception e){finish(null,"Не удалось запустить Python.");}
            }
            @Override public void onServiceDisconnected(ComponentName name){finish(null,"Процесс Python завершился.");}
        };
        try{
            bound=context.bindService(new Intent(context,ToxicPythonService.class),connection,Context.BIND_AUTO_CREATE);
            if(!bound){finish(null,"Движок недоступен.");return;}
            main.postDelayed(timeout,30000);
        }catch(Exception e){finish(null,"Ошибка подключения движка.");}
    }
    public void cancel(){finish(null,"Выполнение остановлено.");}
    private void finish(String result,String error){
        if(finished)return;finished=true;main.removeCallbacks(timeout);
        if(bound){bound=false;try{context.unbindService(connection);}catch(Exception ignored){}}
        if(callback!=null)callback.done(result,error);
    }
}
