package vn.smartcane;

import android.app.*;
import android.bluetooth.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.location.*;
import android.os.*;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.*;
import org.json.*;
import org.eclipse.paho.client.mqttv3.*;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;
import static java.nio.charset.StandardCharsets.UTF_8;

// BLE và vị trí được xử lý lần lượt trên luồng chính. Paho tự xử lý mạng.
public class Gateway extends Service implements LocationListener {
    static volatile String status="Đã dừng";
    static final String DEVICE="cane-demo-01", PREFIX="cane/"+DEVICE+"/";
    static UUID uuid(int n){return UUID.fromString("612ed00"+n+"-9fc3-4710-9650-35ccb2c34700");}
    final Handler ui=new Handler(Looper.getMainLooper());
    BluetoothDevice cane;
    BluetoothGatt gatt;
    BluetoothGattCharacteristic data,ack;
    String ble="Đang tìm gậy",net="Chỉ BLE",confirmed="",stored="",lastSent="",detail="";
    byte[] key,receipt;
    boolean running,busy,share,connecting;
    String startupError;
    long started,readAt,nextBle,nextNet,teleAt,sosAt,lastT=-1,lastBoot=-1,locationAt;
    JSONObject frame;
    Location phone;
    LocationManager lm;
    MqttAsyncClient mqtt;
    MqttConnectOptions options;
    SharedPreferences queue;
    NotificationManager nm;
    public IBinder onBind(Intent intent){return null;}
    static long now(){return SystemClock.elapsedRealtime();}
    static byte[] unhex(String v){
        byte[] bytes=new byte[v.length()/2];
        for(int i=0;i<bytes.length;i++)bytes[i]=(byte)Integer.parseInt(v.substring(i*2,i*2+2),16);
        return bytes;
    }
    Notification notification(String text){
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,Main.class),PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this,"cane").setContentTitle("SmartCane • Đang hoạt động")
          .setContentText(text).setSmallIcon(android.R.drawable.stat_notify_sync)
          .setContentIntent(open).setOnlyAlertOnce(true).setOngoing(true).build();
    }
    public int onStartCommand(Intent i,int flags,int id){
        if(running||i==null)return START_NOT_STICKY;
        running=true;share=i.getBooleanExtra("location",false);
        nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("cane","Kết nối gậy",NotificationManager.IMPORTANCE_LOW));
        int mode=ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE;
        if(share)mode|=ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
        try{
            startForeground(42,notification("Đang kết nối"),mode);
            key=unhex(i.getStringExtra("key"));
            cane=getSystemService(BluetoothManager.class).getAdapter().getRemoteDevice(i.getStringExtra("mac"));
            queue=getSharedPreferences("sos-"+cane.getAddress()+"-"+i.getStringExtra("host"),0);
            lm=getSystemService(LocationManager.class);
            if(share)for(String name:new String[]{"gps","network","fused"}){
                try{lm.requestLocationUpdates(name,5000,0,this);}catch(Exception ignored){}
            }
            String host=i.getStringExtra("host");
            if(!host.isEmpty()){
                mqtt=new MqttAsyncClient("ssl://"+host+":8883","android-"+DEVICE,new MemoryPersistence());
                options=new MqttConnectOptions();options.setConnectionTimeout(10);options.setKeepAliveInterval(30);
                options.setHttpsHostnameVerificationEnabled(true);options.setCleanSession(true);
                options.setUserName(i.getStringExtra("user"));options.setPassword(i.getStringExtra("password").toCharArray());
                mqtt.setCallback(callback);net="Đang kết nối MQTT";
            }
            ui.post(tick);
        }catch(Exception e){startupError="Lỗi khởi động "+e.getClass().getSimpleName();stopSelf();}
        return START_NOT_STICKY;
    }
    public void onDestroy(){
        running=false;ui.removeCallbacksAndMessages(null);
        if(lm!=null)lm.removeUpdates(this);
        closeBle("Đã dừng");
        if(mqtt!=null)new Thread(()->{try{mqtt.disconnectForcibly(0,500); }catch(Exception ignored){}
            try{mqtt.close(true);}catch(Exception ignored){}}).start();
        status=startupError==null?"Đã dừng":startupError;super.onDestroy();
    }
    public void onLocationChanged(Location l){
        long age=now()-l.getElapsedRealtimeNanos()/1000000;
        if(age<0||age>30000||!l.hasAccuracy()||l.getAccuracy()>100)return;
        if(phone==null||now()-locationAt>12000||l.getAccuracy()<=phone.getAccuracy()){
            phone=l;locationAt=now()-age;
        }
    }
    public void onProviderDisabled(String p){}
    public void onProviderEnabled(String p){}
    public void onStatusChanged(String p,int status,Bundle b){}

    void closeBle(String why){
        BluetoothGatt old=gatt; gatt=null;data=ack=null;busy=false;frame=null;receipt=null;
        if(old!=null)try{old.close();}catch(Exception ignored){}
        ble=why;nextBle=now()+4000;detail="";
    }
    final BluetoothGattCallback radio=new BluetoothGattCallback(){
        public void onConnectionStateChange(BluetoothGatt g,int code,int state){
            ui.post(()->{
                if(g!=gatt)return;
                if(code!=0||state!=BluetoothProfile.STATE_CONNECTED){closeBle("Mất BLE · thử lại");return;}
                ble="Đã nối · đọc dịch vụ";
                if(!g.requestMtu(512))g.discoverServices();
            });
        }
        public void onMtuChanged(BluetoothGatt g,int mtu,int code){
            ui.post(()->{if(g==gatt)g.discoverServices();});
        }
        public void onServicesDiscovered(BluetoothGatt g,int code){
            ui.post(()->{
                if(g!=gatt)return;
                BluetoothGattService svc=g.getService(uuid(1));
                if(code==0&&svc!=null){data=svc.getCharacteristic(uuid(2));ack=svc.getCharacteristic(uuid(3));}
                if(data==null||ack==null)closeBle("Sai dịch vụ BLE");
            });
        }
        public void onCharacteristicRead(BluetoothGatt g,BluetoothGattCharacteristic c,int code){
            byte[] raw=c.getValue();
            ui.post(()->{if(g!=gatt)return;busy=false;
                if(code!=0){closeBle("Lỗi đọc BLE "+code);return;}
                try{decode(raw);}catch(Exception e){closeBle("Kiểm tra khóa BLE và firmware");}
            });
        }
        public void onCharacteristicWrite(BluetoothGatt g,BluetoothGattCharacteristic c,int code){
            ui.post(()->{if(g==gatt){busy=false;if(code!=0)closeBle("Lỗi gửi xác nhận");}});
        }
    };
    void decode(byte[] raw)throws Exception{
        if(raw==null||raw.length<=28)return;
        Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE,new SecretKeySpec(key,"AES"),new GCMParameterSpec(128,raw,0,12));
        JSONObject f=new JSONObject(new String(cipher.doFinal(raw,12,raw.length-12),UTF_8));
        if(!DEVICE.equals(f.getString("d")))throw new IllegalArgumentException();
        long t=f.getLong("t"),boot=f.getLong("b");
        if(t==lastT&&boot==lastBoot)return;
        lastT=t;lastBoot=boot;
        String event=f.optString("id","");
        receipt=event.isEmpty()?null:unhex(f.getString("r"));
        f.remove("r"); // Mã xác nhận BLE chỉ tồn tại trên điện thoại và gậy.
        frame=f;readAt=now();ble="BLE đã nối";
        detail="\n"+f.getString("z")+"   "+(f.optInt("mm",-1)<0?"—":f.optInt("mm")+" mm")
          +"   ·   Pin "+(f.has("pct")?"~"+f.optInt("pct")+"%":"—")
          +"\nGPS gậy "+(f.optInt("a",99999)<=5000?"có vị trí":"chưa bắt được")
          +"  ·  SOS "+f.optString("p");
        if(!event.isEmpty()&&!event.equals(stored)&&!event.equals(confirmed)&&mqtt!=null
                &&!queue.contains("pending")){
            queue.edit().putString("pending",packet("sos").toString()).apply();
        }
    }
    JSONObject packet(String type)throws JSONException{
        JSONObject j=new JSONObject().put("schema",2).put("device_id",DEVICE).put("type",type)
          .put("sent_ms",System.currentTimeMillis()).put("ble",frame!=null);
        if(frame!=null){
            j.put("cane",frame).put("read_age_ms",Math.max(0,now()-readAt));
            if("sos".equals(type))j.put("event_id",frame.getString("id"));
        }
        if(share&&phone!=null&&lm.isLocationEnabled()&&now()-locationAt<=300000)
            j.put("phone",new JSONObject().put("lat",phone.getLatitude()).put("lon",phone.getLongitude())
             .put("age_ms",now()-locationAt).put("accuracy_m",phone.getAccuracy()));
        return j;
    }
    final MqttCallback callback=new MqttCallback(){
        public void connectionLost(Throwable e){ui.post(()->{net="MQTT mất kết nối";connecting=false;});}
        public void deliveryComplete(IMqttDeliveryToken t){}
        public void messageArrived(String topic,MqttMessage msg){
            if(msg.isRetained())return;
            try{
                JSONObject j=new JSONObject(new String(msg.getPayload(),UTF_8));
                if(!DEVICE.equals(j.getString("device_id")))return;
                String id=j.getString("event_id"),s=j.getString("status");
                ui.post(()->{
                    if(!running)return;
                    if(topic.equals(PREFIX+"event/ack")&&s.equals("confirmed"))confirmed=id;
                    else if(!topic.equals(PREFIX+"event/stored")||!s.equals("stored"))return;
                    stored=id;
                    try{if(id.equals(new JSONObject(queue.getString("pending","{}")).optString("event_id")))
                        queue.edit().remove("pending").apply();}catch(Exception ignored){}
                });
            }catch(Exception ignored){}
        }
    };
    void connect()throws Exception{
        nextNet=now()+10000;connecting=true;
        mqtt.connect(options,null,new IMqttActionListener(){
            public void onFailure(IMqttToken t,Throwable e){ui.post(()->{connecting=false;net="Lỗi MQTT · kiểm tra mạng và tài khoản";});}
            public void onSuccess(IMqttToken t){ui.post(()->{
                connecting=false;if(!running)return;
                try{
                    net="Đang đăng ký nhận xác nhận";
                    mqtt.subscribe(new String[]{PREFIX+"event/ack",PREFIX+"event/stored"},new int[]{1,1},null,
                        new IMqttActionListener(){
                            public void onSuccess(IMqttToken token){
                                int[] q=token.getGrantedQos();
                                boolean ok=q!=null && q.length==2 && q[0]<128 && q[1]<128;
                                ui.post(()->net=ok?"MQTT đã nối":"Kiểm tra quyền đọc xác nhận MQTT");
                            }
                            public void onFailure(IMqttToken token,Throwable err){
                                ui.post(()->net="Không đăng ký được phản hồi MQTT");
                            }
                        });
                    teleAt=sosAt=0;
                }catch(Exception e){net="Lỗi đăng ký MQTT";}
            });}
        });
    }
    void send()throws Exception{
        if(mqtt==null)return;
        if(!mqtt.isConnected()){if(!connecting&&now()>=nextNet)connect();return;}
        if(now()-teleAt>=5000||teleAt==0){
            mqtt.publish(PREFIX+"telemetry",packet("telemetry").toString().getBytes(UTF_8),0,false);
            teleAt=now();
        }
        JSONObject alarm=null;
        if(frame!=null&&frame.has("id"))alarm=packet("sos");
        else if(queue.contains("pending")){
            alarm=new JSONObject(queue.getString("pending","{}"));
            if(!share)alarm.remove("phone");
        }
        if(alarm!=null){
            String id=alarm.getString("event_id");
            if(!id.equals(lastSent)||now()-sosAt>=10000||sosAt==0){
                mqtt.publish(PREFIX+"event/sos",alarm.toString().getBytes(UTF_8),1,false);
                lastSent=id;sosAt=now();
            }
        }
    }
    final Runnable tick=new Runnable(){
        public void run(){
            if(!running)return;
            long n=now();
            try{
                if(gatt==null&&n>=nextBle){
                    started=n;readAt=n;
                    gatt=cane.connectGatt(Gateway.this,false,radio,BluetoothDevice.TRANSPORT_LE);
                    nextBle=n+5000;
                }else if(gatt!=null&&n-readAt>(frame==null?20000:7000))closeBle("Gậy mất dữ liệu");
                else if(gatt!=null&&data!=null&&!busy){
                    if(receipt!=null&&frame!=null&&confirmed.equals(frame.optString("id"))){
                        ack.setValue(receipt);busy=gatt.writeCharacteristic(ack);
                        if(busy)receipt=null;
                    }else busy=gatt.readCharacteristic(data);
                }
            }catch(Exception e){closeBle("Bật lại Bluetooth và quyền kết nối");}
            try{send();}catch(Exception e){connecting=false;net="Lỗi gửi MQTT · thử lại";}
            String s=ble+"  ·  "+net;
            String id=frame==null?"":frame.optString("id","");
            if(!id.isEmpty())s+="\n"+(id.equals(confirmed)?"Đã xác nhận":id.equals(stored)?"Máy chủ đã lưu SOS":"SOS chờ gửi / chờ máy chủ");
            if(share)s+="\nVị trí Android "+(phone!=null&&n-locationAt<=30000?"sẵn sàng":"đang tìm");
            if(!status.equals(s+detail)){status=s+detail;nm.notify(42,notification(s));}
            ui.postDelayed(this,1000);
        }
    };
}
