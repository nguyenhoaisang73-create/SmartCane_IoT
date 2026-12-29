package vn.smartcane;
import android.app.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.content.*;
import android.location.LocationManager;
import android.bluetooth.*;
import android.Manifest.permission;
import java.util.*;

public class Main extends Activity {
    LinearLayout box;
    EditText mac,key,host,user,password;
    CheckBox location;
    TextView info;
    SharedPreferences prefs;
    Handler ui=new Handler(Looper.getMainLooper());
    Runnable refresh=new Runnable(){public void run(){
        info.setText(Gateway.status);
        ui.postDelayed(this,1000);
    }};
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    TextView label(String s,int size){
        TextView t=new TextView(this); t.setText(s); t.setTextSize(size);
        t.setTextColor(0xff123847); t.setPadding(0,dp(9),0,dp(5));box.addView(t);return t;
    }
    EditText field(String title,String name){
        label(title,14);
        EditText e=new EditText(this);e.setSingleLine();
        e.setInputType(name==null?129:145);
        if(name!=null)e.setText(prefs.getString(name,""));
        e.setSaveEnabled(false);box.addView(e);return e;
    }
    void button(String s,int color,View.OnClickListener on){
        Button b=new Button(this); b.setText(s);b.setAllCaps(false);
        b.setTextColor(0xffffffff);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(color));
        b.setOnClickListener(on);box.addView(b);
    }
    public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        prefs=getSharedPreferences("config",0);
        ScrollView scroll=new ScrollView(this);
        box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22),dp(48),dp(22),dp(55));scroll.addView(box);setContentView(scroll);
        label("SmartCane",30).setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        info=label("",16);info.setBackgroundColor(0xffe1f6ef); info.setPadding(24,24,24,24);
        label("01    Kết nối với gậy",20);
        label("Gõ pair trong Serial Monitor. Chỉ nhập khóa trên điện thoại của bạn.",14);
        mac=field("Địa chỉ BLE (AA:BB:CC:DD:EE:FF)","mac");
        key=field("Khóa riêng của gậy · 32 ký tự",null);
        location=new CheckBox(this);location.setText("Cho phép dùng vị trí điện thoại dự phòng, kể cả khi mất liên kết gậy");box.addView(location);
        label("02    Gửi cho người thân",20);
        label("Để trống máy chủ nếu chỉ thử BLE. Khi bật MQTT, vị trí và dữ liệu gậy được gửi đến máy chủ đã chọn.",14);
        host=field("Tên máy chủ MQTT · TLS 8883","host");
        user=field("Tài khoản MQTT của điện thoại","user");
        password=field("Mật khẩu MQTT",null);
        button("Bắt đầu kết nối",0xff00695c,v->start(true));
        button("Dừng chia sẻ",0xff864133,v->stopService(new Intent(this,Gateway.class)));
        label("Dừng trước khi đổi cấu hình. Khóa và mật khẩu chỉ dùng trong phiên này.",14);
    }
    public void onResume(){super.onResume();ui.post(refresh);}
    public void onPause(){ui.removeCallbacks(refresh);super.onPause();}
    String val(EditText e){return e.getText().toString().trim();}
    void tell(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    public void onRequestPermissionsResult(int code,String[] p,int[] result){
        super.onRequestPermissionsResult(code,p,result); if(code==9)start(false);
    }
    void start(boolean ask){
        String m=val(mac).toUpperCase(Locale.ROOT),h=val(host);
        if(!BluetoothAdapter.checkBluetoothAddress(m)||!val(key).matches("[a-fA-F0-9]{32}")){
            tell("Kiểm tra địa chỉ BLE và khóa từ lệnh pair.");return;}
        if(!h.isEmpty()&&(!h.matches("[A-Za-z0-9.-]+")||val(user).isEmpty()||password.length()==0)){
            tell("Nhập tên miền, tài khoản và mật khẩu MQTT.");return;}
        ArrayList<String> p=new ArrayList<>();
        if(Build.VERSION.SDK_INT>=31&&checkSelfPermission(permission.BLUETOOTH_CONNECT)!=0)p.add(permission.BLUETOOTH_CONNECT);
        if(location.isChecked()&&checkSelfPermission(permission.ACCESS_COARSE_LOCATION)!=0){
            p.add(permission.ACCESS_COARSE_LOCATION);p.add(permission.ACCESS_FINE_LOCATION);}
        if(!ask&&!p.isEmpty()){tell("Cần cấp quyền thiết bị ở gần. Có thể bỏ chọn vị trí dự phòng.");return;}
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(permission.POST_NOTIFICATIONS)!=0)p.add(permission.POST_NOTIFICATIONS);
        if(ask&&!p.isEmpty()){requestPermissions(p.toArray(new String[0]),9);return;}
        if(location.isChecked()&&!getSystemService(LocationManager.class).isLocationEnabled()){
            tell("Bật vị trí Android hoặc bỏ chọn dự phòng.");return;}
        BluetoothAdapter a=getSystemService(BluetoothManager.class).getAdapter();
        if(a==null||!a.isEnabled()){tell("Hãy bật Bluetooth.");return;}
        prefs.edit().putString("mac",m).putString("host",h).putString("user",val(user)).apply();
        startForegroundService(new Intent(this,Gateway.class).putExtra("mac",m).putExtra("key",val(key))
          .putExtra("location",location.isChecked()).putExtra("host",h).putExtra("user",val(user))
          .putExtra("password",password.getText().toString()));
    }
}
