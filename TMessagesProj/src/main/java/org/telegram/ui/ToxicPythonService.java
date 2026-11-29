package org.telegram.ui;

import android.app.Service;
import android.app.Application;
import android.content.Intent;
import android.os.*;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

/** Separate, non-exported process for explicitly authorized local Python runs. Not a security sandbox. */
public final class ToxicPythonService extends Service {
    public static final int RUN=1, RESULT=2;
    private final ExecutorService executor=Executors.newSingleThreadExecutor();
    private boolean used;
    public static boolean isEngineProcess(){
        if(Build.VERSION.SDK_INT>=28)return Application.getProcessName().endsWith(":toxicpython");
        try(FileInputStream in=new FileInputStream("/proc/self/cmdline")){
            byte[] b=new byte[256];int n=in.read(b),end=0;while(end<n&&b[end]!=0)end++;
            return new String(b,0,end,StandardCharsets.UTF_8).endsWith(":toxicpython");
        }catch(Exception e){return false;}
    }
    private final Messenger endpoint=new Messenger(new Handler(Looper.getMainLooper(),msg->{
        if(msg.what!=RUN||msg.replyTo==null||used)return true;
        used=true;Messenger callback=msg.replyTo;
        String source=msg.getData().getString("source","");
        executor.execute(()->{
            String result=null,error=null;
            try{
                if(source.isEmpty()||source.length()>65536)throw new IllegalArgumentException("Invalid source");
                if(!Python.isStarted())Python.start(new AndroidPlatform(this));
                result=Python.getInstance().getModule("toxicgram_plugin").callAttr("run_plugin",source,"{\"type\":\"manual\",\"sdk\":\"1.0\"}").toString();
                if(result.length()>40000)throw new IllegalStateException("Result too large");
            }catch(Throwable e){error=e.getClass().getSimpleName();}
            Message reply=Message.obtain(null,RESULT);Bundle b=new Bundle();b.putString("result",result);b.putString("error",error);reply.setData(b);
            try{callback.send(reply);}catch(RemoteException ignored){}
        });
        return true;
    }));
    @Override public IBinder onBind(Intent intent){return endpoint.getBinder();}
    @Override public boolean onUnbind(Intent intent){
        // One invocation per process; even stuck Python is terminated on disconnect.
        android.os.Process.killProcess(android.os.Process.myPid());return false;
    }
}
